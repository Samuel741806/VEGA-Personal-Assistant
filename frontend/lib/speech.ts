"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type Segment = { text: string; tamil: boolean };

const TAMIL_CHAR = /[\u0B80-\u0BFF]/;

/**
 * Split a bilingual reply into Tamil and English runs so each can be spoken
 * with the right voice.
 */
export function splitByScript(text: string): Segment[] {
  const segments: Segment[] = [];
  let current = "";
  let currentIsTamil: boolean | null = null;

  for (const char of text) {
    if (!char.trim()) {
      if (current) current += char;
      continue;
    }
    const isTamil = TAMIL_CHAR.test(char);
    if (currentIsTamil === null) {
      currentIsTamil = isTamil;
      current += char;
    } else if (isTamil === currentIsTamil) {
      current += char;
    } else {
      segments.push({ text: current, tamil: currentIsTamil });
      current = char;
      currentIsTamil = isTamil;
    }
  }
  if (current) segments.push({ text: current, tamil: currentIsTamil ?? false });
  return segments;
}

function stripForSpeech(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/[*_#>]/g, " ")
    .replace(/`/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export function stopSpeaking(): void {
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}

export function speakBilingual(input: string): void {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;

  window.speechSynthesis.cancel();
  const plain = stripForSpeech(input);
  if (!plain) return;

  const trimmed = plain.length > 650 ? `${plain.slice(0, 640).replace(/\s+\S*$/, "")}…` : plain;
  const voices = window.speechSynthesis.getVoices();
  const tamilVoice = voices.find((voice) => voice.lang.toLowerCase().startsWith("ta"));
  const englishVoice =
    voices.find((voice) => voice.lang.toLowerCase() === "en-in") ??
    voices.find((voice) => voice.lang.toLowerCase().startsWith("en"));

  for (const segment of splitByScript(trimmed)) {
    const utterance = new SpeechSynthesisUtterance(segment.text);
    utterance.lang = segment.tamil ? "ta-IN" : "en-IN";
    const voice = segment.tamil ? tamilVoice : englishVoice;
    if (voice) utterance.voice = voice;
    utterance.rate = 1;
    utterance.pitch = 1.02;
    utterance.volume = 1;
    window.speechSynthesis.speak(utterance);
  }
}

export function useSpeechRecognition(lang: string, onFinal: (text: string) => void) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const recognitionRef = useRef<any>(null);
  const listeningRef = useRef(false);
  const finalRef = useRef(onFinal);

  useEffect(() => {
    finalRef.current = onFinal;
  }, [onFinal]);

  useEffect(() => {
    const speechWindow = window as any;
    setSupported(Boolean(speechWindow.SpeechRecognition || speechWindow.webkitSpeechRecognition));
    return () => {
      recognitionRef.current?.abort?.();
    };
  }, []);

  useEffect(() => {
    recognitionRef.current?.abort?.();
    listeningRef.current = false;
    setListening(false);
    setInterim("");
  }, [lang]);

  const stop = useCallback(() => {
    recognitionRef.current?.stop?.();
    listeningRef.current = false;
    setListening(false);
  }, []);

  const start = useCallback(() => {
    if (listeningRef.current) return;
    const speechWindow = window as any;
    const SpeechRecognitionCtor = speechWindow.SpeechRecognition || speechWindow.webkitSpeechRecognition;
    if (!SpeechRecognitionCtor) return;

    try {
      const recognition = new SpeechRecognitionCtor();
      recognition.lang = lang;
      recognition.interimResults = true;
      recognition.continuous = false;
      recognition.maxAlternatives = 1;

      recognition.onresult = (event: any) => {
        let interimText = "";
        let finalText = "";
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
          const transcript = event.results[index][0].transcript;
          if (event.results[index].isFinal) finalText += transcript;
          else interimText += transcript;
        }
        setInterim(interimText);
        if (finalText.trim()) {
          setInterim("");
          finalRef.current(finalText.trim());
        }
      };
      recognition.onerror = (event: any) => {
        listeningRef.current = false;
        setListening(false);
        setInterim("");
        if (event?.error && !["no-speech", "aborted", "network"].includes(event.error)) {
          console.warn("Speech recognition error:", event.error);
        }
      };
      recognition.onend = () => {
        listeningRef.current = false;
        setListening(false);
        setInterim("");
      };

      recognitionRef.current = recognition;
      recognition.start();
      listeningRef.current = true;
      setListening(true);
    } catch (error) {
      listeningRef.current = false;
      setListening(false);
      console.warn("Could not start speech recognition:", error);
    }
  }, [lang]);

  return { supported, listening, interim, start, stop };
}

/**
 * Record a single utterance for Whisper. Browser SpeechRecognition is limited
 * to one language per session; this recorder captures natural code-switching
 * and lets the backend transcribe it.
 */
export function useAudioRecorder(onComplete: (blob: Blob) => void) {
  const [supported, setSupported] = useState(false);
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const timerRef = useRef<number | null>(null);
  const discardRef = useRef(false);
  const completeRef = useRef(onComplete);

  useEffect(() => {
    completeRef.current = onComplete;
  }, [onComplete]);

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const cleanupStream = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }, []);

  useEffect(() => {
    setSupported(
      typeof window !== "undefined" &&
        typeof MediaRecorder !== "undefined" &&
        Boolean(navigator.mediaDevices?.getUserMedia),
    );
    return () => {
      discardRef.current = true;
      recorderRef.current?.stop?.();
      clearTimer();
      cleanupStream();
    };
  }, [clearTimer, cleanupStream]);

  const stop = useCallback(() => {
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
  }, []);

  const cancel = useCallback(() => {
    discardRef.current = true;
    stop();
  }, [stop]);

  const start = useCallback(async () => {
    if (recorderRef.current && recorderRef.current.state !== "inactive") return;
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const preferred = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((type) =>
        typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(type),
      );
      const recorder = new MediaRecorder(stream, preferred ? { mimeType: preferred } : undefined);
      chunksRef.current = [];
      discardRef.current = false;

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onerror = () => {
        setError("The microphone stopped unexpectedly. Please try again.");
        setRecording(false);
        clearTimer();
        cleanupStream();
      };
      recorder.onstop = () => {
        clearTimer();
        const type = recorder.mimeType || preferred || "audio/webm";
        const blob = new Blob(chunksRef.current, { type });
        chunksRef.current = [];
        cleanupStream();
        recorderRef.current = null;
        setRecording(false);
        setSeconds(0);
        if (!discardRef.current && blob.size > 0) completeRef.current(blob);
        discardRef.current = false;
      };

      recorder.start();
      recorderRef.current = recorder;
      streamRef.current = stream;
      setRecording(true);
      setSeconds(0);
      timerRef.current = window.setInterval(() => setSeconds((value) => value + 1), 1000);
    } catch {
      setError("Microphone access was blocked. Allow it in the browser and try again.");
      setRecording(false);
      cleanupStream();
    }
  }, [clearTimer, cleanupStream]);

  return { supported, recording, seconds, error, start, stop, cancel };
}

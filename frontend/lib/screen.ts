"use client";

export function screenCaptureSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof navigator.mediaDevices?.getDisplayMedia === "function"
  );
}

/**
 * Ask the user to share a screen and return a single PNG frame. The stream is
 * stopped immediately after capture so the browser's sharing indicator clears.
 */
export async function captureScreenFrame(): Promise<Blob> {
  if (!screenCaptureSupported()) {
    throw new Error("Screen capture needs Chrome or Edge on localhost.");
  }

  const stream = await navigator.mediaDevices.getDisplayMedia({
    video: { frameRate: 5 },
    audio: false,
  });

  try {
    const video = document.createElement("video");
    video.muted = true;
    video.playsInline = true;
    video.srcObject = stream;

    await new Promise<void>((resolve, reject) => {
      video.onloadedmetadata = () => resolve();
      video.onerror = () => reject(new Error("Could not read the screen capture."));
    });
    await video.play();
    await new Promise((resolve) => window.setTimeout(resolve, 220));

    const sourceWidth = video.videoWidth || 1280;
    const sourceHeight = video.videoHeight || 720;
    const scale = Math.min(1, 1600 / sourceWidth);
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(sourceWidth * scale);
    canvas.height = Math.round(sourceHeight * scale);

    const context = canvas.getContext("2d");
    if (!context) throw new Error("Could not prepare the screenshot.");
    context.drawImage(video, 0, 0, canvas.width, canvas.height);

    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, "image/png"),
    );
    if (!blob) throw new Error("Could not encode the screenshot.");
    return blob;
  } finally {
    stream.getTracks().forEach((track) => track.stop());
  }
}

export function pollWhileVisible(
  task: () => void | Promise<void>,
  delay: number,
  { immediate = true } = {},
): () => void {
  let stopped = false;
  let running = false;
  let timer: number | undefined;

  const clearTimer = () => {
    if (timer !== undefined) window.clearTimeout(timer);
    timer = undefined;
  };

  const run = async () => {
    if (stopped || running || document.visibilityState !== "visible") return;
    running = true;
    try {
      await task();
    } finally {
      running = false;
      if (!stopped && document.visibilityState === "visible") {
        timer = window.setTimeout(run, delay);
      }
    }
  };

  const onVisibilityChange = () => {
    clearTimer();
    if (document.visibilityState === "visible") void run();
  };

  document.addEventListener("visibilitychange", onVisibilityChange);
  if (immediate) void run();
  else if (document.visibilityState === "visible") timer = window.setTimeout(run, delay);
  return () => {
    stopped = true;
    clearTimer();
    document.removeEventListener("visibilitychange", onVisibilityChange);
  };
}

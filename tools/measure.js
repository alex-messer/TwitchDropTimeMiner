// Measures the page it is loaded into, then sends the results to the measuring script.
(async () => {
  const frame = () => new Promise(requestAnimationFrame);
  const percentile = (values, share) => values.toSorted((a, b) => a - b)[Math.floor((values.length - 1) * share)];

  // timers firing late show how long the page was blocked
  let longestBlock = 0;
  let last = performance.now();
  const timer = setInterval(() => {
    const now = performance.now();
    longestBlock = Math.max(longestBlock, now - last - 10);
    last = now;
  }, 10);

  while (!document.querySelector("article")) await frame();
  await frame();
  const firstContent = performance.timeOrigin + performance.now();

  const scroller = document.querySelector("[data-scroller]") ?? document.scrollingElement;
  const frames = [];
  let previous = await frame();
  for (let i = 0; i < 180; i++) {
    scroller.scrollBy(0, 60);
    const now = await frame();
    frames.push(now - previous);
    previous = now;
  }
  clearInterval(timer);
  await fetch("/result", {
    method: "POST",
    body: JSON.stringify({
      firstContent,
      scrolled: scroller.scrollTop,
      scrollMedian: percentile(frames, 0.5),
      scrollP95: percentile(frames, 0.95),
      longestBlock,
      userAgent: navigator.userAgent,
    }),
  });
})();

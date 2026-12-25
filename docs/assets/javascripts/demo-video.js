// The demo video has one file per color scheme, and only one of them is visible.
// When the scheme changes, the visible file takes over: same moment, sound, and captions.
new MutationObserver(() => {
  document.querySelectorAll(".hs-video").forEach((figure) => {
    const videos = [...figure.querySelectorAll("video")];
    const next = videos.find((video) => video.offsetParent !== null);
    const last = videos.find((video) => video !== next);
    if (!next || !last) return;
    next.volume = last.volume;
    next.muted = last.muted;
    next.textTracks[0].mode = last.textTracks[0].mode;
    const playing = !last.paused && !last.ended;
    if (!playing && last.currentTime === 0) return;
    last.pause();
    next.preload = "auto";
    next.currentTime = last.currentTime;
    last.currentTime = 0;
    if (playing) next.play().catch(() => {});
  });
}).observe(document.body, { attributes: true, attributeFilter: ["data-md-color-scheme"] });

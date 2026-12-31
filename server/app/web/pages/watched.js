// After a video was watched: how it ran, for the log here and on the server.
import { useEffect } from '../lib.js';
import { Playback } from '../logic/playback.js';
import { api } from '../store.js';
import { log } from '../log.js';

/** Follows the player in [player], a ref, for as long as [on] is true. */
export function useWatched(player, recipe, on) {
  useEffect(() => {
    const video = on && player.current;
    if (!video) return undefined;
    const began = performance.now();
    const run = new Playback(() => (performance.now() - began) / 1000);
    let waiting = false;
    let pictures = {};
    let problem = '';
    const take = () => {
      run.take({ position: video.currentTime, playing: !video.paused && !video.seeking, waiting });
      pictures = video.getVideoPlaybackQuality?.() ?? pictures;
    };
    const events = {
      loadeddata: () => run.ready(), timeupdate: take, pause: take, seeking: take, seeked: take,
      // moving to another place makes it wait too, which isn't the server being slow
      waiting: () => { waiting = !video.seeking && run.began > 0; take(); },
      playing: () => { waiting = false; take(); },
      error: () => { problem = video.error?.message || `the player stopped (${video.error?.code ?? '?'})`; },
    };
    for (const [name, what] of Object.entries(events)) video.addEventListener(name, what);
    return () => {
      take();
      for (const [name, what] of Object.entries(events)) video.removeEventListener(name, what);
      if (run.played < 1 && !problem) return;
      const how = { ...run.result, pictures: pictures.totalVideoFrames ?? 0, skipped: pictures.droppedVideoFrames ?? 0, problem: problem.slice(0, 400) };
      const said = `${Math.round(how.played)} s watched in ${Math.round(how.took)} s, waited ${how.waits} times, ${how.skipped} of ${how.pictures} pictures skipped`;
      api.post(`/api/recipes/${recipe}/video/played`, how).then((told) => told?.video, () => '')
        .then((about) => log[problem ? 'warning' : 'info'](problem ? "The video couldn't be played" : 'Closed the video', { source: 'video', details: [problem, said, about].filter(Boolean).join('\n') }));
    };
  }, [recipe, on]);
}

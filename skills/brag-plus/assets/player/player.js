// brag-plus series player: WAI-ARIA tabs (automatic activation), click to play, captions
// on, one transcript per clip, and an Up next button that waits for a click. Nothing here
// runs code from text, writes markup from strings or sets inline styles, so it works
// under a strict content security policy (script-src 'self'; style-src 'self').
(() => {
  'use strict';

  const DURATION = /^\d+:\d{2}$/;
  const KEYS = 'captions,duration,poster,src,title';

  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  };
  const button = (cls, text) => {
    const node = el('button', cls, text);
    node.type = 'button';
    return node;
  };

  // A clip list that does not match the tabs exactly is an error, never a silent fallback.
  const validate = (list, ids) => {
    for (const key of Object.keys(list)) {
      if (!ids.includes(key)) throw new Error(`unknown clip "${key}"`);
    }
    for (const id of ids) {
      const entry = list[id];
      const ok = entry && typeof entry === 'object' && !Array.isArray(entry)
        && Object.keys(entry).sort().join() === KEYS
        && Object.values(entry).every((v) => typeof v === 'string')
        && DURATION.test(entry.duration);
      if (!ok) throw new Error(`malformed or missing clip "${id}"`);
    }
  };

  const init = (root) => {
    const tablist = root.querySelector('[role="tablist"]');
    const tabs = tablist ? [...tablist.querySelectorAll('[role="tab"]')] : [];
    // Markup still being added: look again on the next change instead of giving up.
    if (tabs.length === 0 || root.dataset.bpReady) return;
    root.dataset.bpReady = '1';
    const panels = tabs.map((t) => [...root.querySelectorAll('[role="tabpanel"]')]
      .find((p) => p.id === t.getAttribute('aria-controls')));
    const videos = () => root.querySelectorAll('video');

    const syncTranscripts = (index) => {
      for (const t of root.querySelectorAll('.bp-transcript')) {
        t.hidden = t.dataset.clip !== tabs[index].dataset.clip;
      }
    };
    const select = (index, { focus = false } = {}) => {
      // Only a change of tab pauses; choosing the current tab leaves its clip playing.
      if (tabs[index].getAttribute('aria-selected') !== 'true') {
        for (const v of videos()) v.pause();
        tabs.forEach((t, j) => {
          t.setAttribute('aria-selected', String(j === index));
          t.tabIndex = j === index ? 0 : -1;
          panels[j].hidden = j !== index;
        });
        syncTranscripts(index);
      }
      if (focus) tabs[index].focus({ preventScroll: true });
    };
    tabs.forEach((t, i) => t.addEventListener('click', () => select(i, { focus: true })));
    tablist.addEventListener('keydown', (e) => {
      const i = tabs.indexOf(e.target);
      const n = tabs.length;
      const to = { ArrowRight: (i + 1) % n, ArrowLeft: (i - 1 + n) % n, Home: 0, End: n - 1 }[e.key];
      if (i < 0 || to === undefined) return;
      e.preventDefault();
      select(to, { focus: true });
    });
    syncTranscripts(Math.max(0, tabs.findIndex((t) => t.getAttribute('aria-selected') === 'true')));

    // The tabs work above whatever the clip list holds; a bad list only costs the clips.
    const problem = el('div', 'bp-error');
    problem.setAttribute('role', 'alert');
    problem.hidden = true;
    const message = el('p');
    const retry = button('bp-retry', 'Try again');
    problem.append(message, retry);
    tablist.after(problem);

    const clips = [];
    // play() runs synchronously inside a click, so a browser accepts it as the viewer's.
    const start = (clip) => {
      if (!clip.video) {
        const v = el('video', 'bp-video');
        v.controls = true;
        v.playsInline = true;
        v.preload = 'metadata';
        v.poster = clip.entry.poster;
        const source = el('source');
        source.src = clip.entry.src;
        source.type = 'video/mp4';
        const track = el('track');
        track.kind = 'captions';
        track.srclang = 'en';
        track.label = 'English';
        track.src = clip.entry.captions;
        track.default = true;
        v.append(source, track);
        track.track.mode = 'showing';
        v.addEventListener('play', () => {
          clip.ended.hidden = true;
          for (const other of videos()) if (other !== v) other.pause();
        });
        v.addEventListener('ended', () => { clip.ended.hidden = false; });
        v.addEventListener('error', () => { clip.failed.hidden = false; });
        clip.panel.append(v);
        clip.video = v;
      }
      clip.failed.hidden = true;
      clip.ended.hidden = true;
      for (const part of clip.cover) part.hidden = true;
      clip.video.play().catch(() => { clip.video.controls = true; });
    };

    const build = (list) => {
      tabs.forEach((t, i) => {
        const entry = list[t.dataset.clip];
        const panel = panels[i];
        const isLast = i === tabs.length - 1;
        const poster = panel.querySelector('.bp-poster');
        const play = button('bp-play', 'Play');
        play.setAttribute('aria-label', `Play: ${entry.title} (${entry.duration})`);
        const length = el('span', 'bp-duration', entry.duration);
        length.setAttribute('aria-hidden', 'true');

        const ended = el('div', 'bp-ended');
        ended.hidden = true;
        const actions = el('div', 'bp-actions');
        let next = null;
        if (!isLast) {
          ended.append(el('p', 'bp-upnext', 'Up next'));
          next = button('bp-next', `Next: ${list[tabs[i + 1].dataset.clip].title} →`);
          actions.append(next);
        }
        const replay = button('bp-replay', 'Replay clip');
        actions.append(replay);
        ended.append(actions);

        const failed = el('div', 'bp-error');
        failed.setAttribute('role', 'alert');
        failed.hidden = true;
        const again = button('bp-retry', 'Try again');
        failed.append(el('p', null, 'This clip did not load.'), again);

        panel.append(play, length, ended, failed);
        const clip = { entry, panel, ended, failed, video: null, cover: [poster, play, length] };
        clips.push(clip);
        play.addEventListener('click', () => start(clip));
        poster.addEventListener('click', () => start(clip));
        replay.addEventListener('click', () => {
          clip.video.currentTime = 0;
          start(clip);
        });
        again.addEventListener('click', () => {
          clip.video.load();
          start(clip);
        });
        if (next) {
          next.addEventListener('click', () => {
            select(i + 1, { focus: true });
            start(clips[i + 1]);
          });
        }
      });
    };

    const load = () => {
      problem.hidden = true;
      try {
        const list = JSON.parse(root.querySelector('script[data-bp-clips]').textContent);
        validate(list, tabs.map((t) => t.dataset.clip));
        if (clips.length === 0) build(list);
      } catch (err) {
        message.textContent = `The clips could not be set up: ${err.message}`;
        problem.hidden = false;
      }
    };
    retry.addEventListener('click', load);
    load();
  };

  const scan = () => document.querySelectorAll('[data-bp-series]').forEach(init);
  const start = () => {
    scan();
    // Markup a site renders after load (React and the like) is picked up here.
    new MutationObserver(scan).observe(document.body, { childList: true, subtree: true });
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();

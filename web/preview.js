(() => {
  'use strict';
  const width = 160, height = 90, pixels = width * height, samples = 30;
  const $ = id => document.getElementById(id);
  const list = selector => [...document.querySelectorAll(selector)];
  const frameButtons = list('[data-frame]');
  const caseButtons = list('[data-delta]');
  const exampleButtons = list('[data-example]');
  const examples = /* bundled examples */ {};
  const work = document.querySelector('.work');
  const picker = $('videoFile');
  const player = $('playback');
  const strings = {
    private: 'Processed on this device only',
    title: 'Loop preview',
    subtitle: 'Check the loop boundary and spot clips with too little motion.',
    open: 'Choose video', drop: 'or drop one video here',
    limits: 'MP4, MOV, WebM, 0.5–60 s, ≤ 100 MiB',
    try: 'Try a sample', loop: 'Loop', still: 'Still', cut: 'Hard cut',
    cancel: 'Cancel', clear: 'Clear', gray: 'Grayscale',
    frames: 'View sampled frames', first: 'Start', peak: 'Biggest interior change', last: 'End',
    seam: 'End-to-start difference', motion: 'Peak motion', second: 'Second-highest motion',
    copy: 'Copy report', download: 'Save JSON',
    scope: 'Visual preview only. Sampling may miss flashes or the actual last frame. Before delivery, run strict decoding and a full scan in the FrameGate CLI, then watch the loop several times.',
    probes: 'Test the 1.5% boundary',
    probeHint: 'These are sums of absolute gray differences. Adjacent cases change one pixel of the last frame by one level.',
    method: 'How the check works',
    sampling: 'The browser samples 30 evenly spaced times from the start to 1 ms before the end. Frames are resized to 160 × 90 and converted from RGB to grayscale. Times are seek targets and may resolve to duplicate frames. Synthetic patterns show sample indices instead.',
    calculation: 'MoonBit analyze_gray selects the first frame, the most changed interior frame and the last frame. audit_motion checks that the mean absolute end-to-start gray difference divided by 255 is at most 1.5%. The two largest differences from the first frame must both reach 5%.',
    exclude: 'No checks for encoding, audio, resolution, contracted duration or file integrity. Browser decoding and color conversion may differ from FFmpeg. Maximum 60 seconds, 100 MiB and 33,554,432 pixels. Codec support depends on your browser.',
    json: 'Inspect report JSON',
    privacy: 'Only copied or downloaded on request. Reports contain sampling times and measurements, without filenames or images. They cannot be replayed as CLI evidence.',
    engine: 'Local analysis powered by MoonBit',
    repo: 'View source on GitHub (online)',
  };
  const messages = {
    loading: ['正在本机打开视频…', 'Opening video locally…'],
    sampling: ['正在取样', 'Sampling'],
    empty: ['已清空预览。请选择一个视频或试试临界值。', 'Preview cleared. Choose a video or try a boundary case.'],
    cancelled: ['已取消读取，预览已清空。', 'Reading cancelled. Preview cleared.'],
    failed: ['本次未判定。', 'No result. '],
    size: ['请选择 100 MiB 以内的非空视频。', 'Choose a non-empty video up to 100 MiB.'],
    header: ['未识别文件头，请选择 MP4、MOV 或 WebM 视频。', 'Unknown file header. Choose an MP4, MOV or WebM video.'],
    count: ['一次只能检查一个视频。', 'Choose one video at a time.'],
    decode: ['浏览器无法解码，请尝试兼容的 MP4 或 WebM。', 'Cannot decode this file. Try a compatible MP4 or WebM video.'],
    duration: ['请选择时长已知且在 0.5–60 秒之间的视频。', 'Choose a video with a known duration of 0.5–60 seconds.'],
    resolution: ['视频尺寸未知或超出预览范围。', 'Video dimensions are unavailable or too large.'],
    timeout: ['定位视频超时，请重新选择视频。', 'Video seek timed out. Choose another file.'],
    read: ['无法读取视频，请重新选择本机文件。', 'Could not read the video. Choose a file on this device.'],
    incomplete: ['未得到完整的测量结果，请重新取样。', 'Measurements incomplete. Try sampling again.'],
    passed: ['画面规则通过', 'Visual checks passed'],
    rejected: ['画面规则未通过', 'Visual checks failed'],
    advice: ['采样符合阈值。请连续播放复看循环节奏和局部跳变。', 'Samples meet the limits. Replay the loop to check pacing and local jumps.'],
    'frame.seam': ['首尾差过大，检查结尾回到开头时的跳变。', 'The endpoints differ too much. Check the transition back to the start. '],
    'frame.motion': ['整体变化不足。检查静止画面或只在小范围活动的区域。', 'Too little overall change. Check for stills or motion confined to a small area. '],
    'frame.isolated': ['只有一次变化达标。请检查闪帧或孤立跳变。', 'Only one sample changed enough. Check for a flash or an isolated jump. '],
    okay: ['达标', 'In range'], low: ['不足', 'Too low'],
    upper: ['上限 ≤ ', 'Limit ≤ '], lower: ['下限 ≥ ', 'Minimum ≥ '],
    examples: ['内置短片', 'Sample'], pattern: ['合成边界示例', 'Synthetic boundary pattern'],
    play: ['静音连播', 'Loop playback'], pause: ['暂停', 'Pause'], resume: ['继续连播', 'Resume loop'],
    original: ['静音原片，选择缩略图返回采样画面', 'Muted original. Choose a thumbnail to return to the sample.'],
    playbackFailed: ['原片连播失败，已保留采样画面和报告。', 'Playback failed. The samples and report are still available.'],
    samples: ['30 点采样', '30 samples'], index: ['样本', 'Sample'],
    goal: ['目标时间', 'Seek target'],
    copied: ['报告已复制，不含文件名和画面。', 'Report copied without filename or images.'],
    manual: ['请手动复制下方选中的 JSON，或下载报告。', 'Copy the selected JSON below manually or save the report.'],
    saving: ['已请求保存报告。', 'Report download requested.'],
  };
  const labels = list('[data-i]').map(node => [node, node.textContent]);
  let english = false;
  let current = null, reading = null, status = null, exportMessage = '';
  const message = key => messages[key]?.[english ? 1 : 0] ?? key;
  const label = key => labels.find(([n]) => n.dataset.i === key)[0].textContent;
  const percent = (x, precision = 1) => (x * 100).toFixed(precision) + '%';
  const stamp = index => current.seconds
    ? current.seconds[index].toFixed(3) + ' s' : '#' + index;

  function refreshStatus() {
    const { key, step, error } = status || {};
    $('status').hidden = !key;
    $('notice').dataset.error = String(!!error);
    $('notice').textContent = key ? (error ? message('failed') : '') + message(key)
      + (step ? ' ' + step + ' / ' + samples : '') : '';
    $('progress').hidden = $('cancel').hidden = !reading;
    $('progress').value = step || 0;
    $('exportNotice').textContent = exportMessage ? message(exportMessage) : '';
  }

  function localize() {
    document.documentElement.lang = english ? 'en' : 'zh-CN';
    document.title = 'FrameGate · ' + (english ? strings.title : '循环视频预检');
    $('languageLabel').textContent = english ? '中文' : 'English';
    $('language').lang = english ? 'zh-CN' : 'en';
    for (const [el, chinese] of labels) el.textContent = english ? strings[el.dataset.i] : chinese;
    if (current) render();
    refreshStatus();
  }

  // All planes are contiguous. Color pixels are for display only.
  function grayscale(rgba, bytes, frame) {
    for (let j = 0; j < pixels; ++j) {
      const p = j * 4;
      bytes[frame * pixels + j] = (54 * rgba[p] + 183 * rgba[p + 1] + 19 * rgba[p + 2] + 128) >> 8;
    }
  }

  // Procedural twilight over water. RGB channels stay below 251 so we can
  // increase all three by the same amount and control the final gray sum exactly.
  function synthetic(delta) {
    const bytes = new Uint8Array(samples * pixels);
    const colors = new Uint8ClampedArray(bytes.length * 4);
    for (let i = 0; i < samples; ++i) {
      const phase = Math.sin(i * Math.PI / (samples - 1)) ** 2;
      const sun = 103 - 47 * phase, top = 35 - 12 * phase;
      const rgba = colors.subarray(i * pixels * 4, (i + 1) * pixels * 4);
      for (let y = 0; y < height; y++) {
        for (let x = 0; x < width; x++) {
          const j = y * width + x;
          if (i === samples - 1) {
            const offset = (j < 11880 ? 4 : 3) + (j === 0 ? delta : 0);
            for (let c = 0; c < 3; c++) rgba[4 * j + c] = colors[4 * j + c] + offset;
          } else {
            const dy = y - 56;
            const glow = Math.max(0, 1 - Math.abs(x - sun) / 85);
            const band = Math.min(1, (y + phase * 10) / 50);
            let r = 44 + band * 155 + glow * 42;
            let g = 62 + band * 71 + glow * 22;
            let b = 126 + band * 17;
            if ((x - sun) ** 2 + (y - top) ** 2 < 18 ** 2) [r, g, b] = [250, 219, 142];
            if (y > 43 + 5 * Math.sin(x / 13) + 3 * Math.sin(x / 5) + Math.sin(x / 2)) {
              [r, g, b] = [108, 78, 126];
            }
            if (y > 56 - Math.abs(80 - x) * .24 + 4 * Math.sin(x / 9 + .4) + Math.sin(x / 2)) {
              [r, g, b] = [56, 60, 105];
            }
            if (dy >= 0) {
              const ripple = Math.sin(x * .63 + y * 5 + phase * 8) + Math.sin(y * 21 + x * .11);
              r = 132 - dy * 2.9 + ripple * 11;
              g = 103 - dy * 1.1 + ripple * 10;
              b = 154 - dy * 1.5 + ripple * 12;
              if (Math.abs(x - sun + 5 * ripple) < 12 + Math.sin(y * 8) * 8 - dy * .24) {
                [r, g, b] = [242, 165 + ripple * 15, 102];
              }
            }
            if (y > 29 + x * .67 + Math.sin(x / 4) * 3 && y < 64 - x * .14 ||
                y > 33 + (160 - x) * .65 + Math.sin(x / 5) * 4 && y < 60 - (160 - x) * .09 ||
                y > 80 + x * .15 + Math.sin(x / 6) * 2 || y > 74 + (160 - x) * .45) {
              [r, g, b] = [22, 41, 72];
            }
            rgba[4 * j] = r;
            rgba[4 * j + 1] = g;
            rgba[4 * j + 2] = b;
          }
          rgba[4 * j + 3] = 255;
        }
      }
      grayscale(rgba, bytes, i);
    }
    return { bytes, colors, delta, kind: 'synthetic' };
  }

  function paint(canvas, index) {
    const ctx = canvas.getContext('2d');
    const image = ctx.createImageData(width, height);
    if (current.gray) {
      for (let j = 0; j < pixels; j++) {
        const y = current.bytes[index * pixels + j];
        image.data.set([y, y, y, 255], 4 * j);
      }
    } else {
      image.data.set(current.colors.subarray(index * pixels * 4, (index + 1) * pixels * 4));
    }
    canvas.dataset.synthetic = String(current.kind === 'synthetic');
    ctx.putImageData(image, 0, 0);
  }

  function showFrame(kind) {
    if (!current) return;
    current.selected = kind;
    const index = current.indices[kind];
    paint($('plane'), index);
    $('stamp').textContent = (current.seconds ? message('goal') : message('index')) + ' ' + stamp(index);
    $('plane').setAttribute('aria-label', label(kind) + ' · ' + $('stamp').textContent);
    for (const button of frameButtons) {
      const id = button.dataset.frame;
      button.querySelector('.time').textContent = stamp(current.indices[id]);
      paint(button.querySelector('canvas'), current.indices[id]);
    }
    syncPlayback();
  }

  // Playback never feeds the rules. Only a user click creates the second
  // Blob URL for the original video. The sampling URL has already been freed.
  function syncPlayback() {
    const active = !!current?.playURL;
    $('play').hidden = !current?.file;
    player.hidden = !active;
    $('stamp').hidden = $('gray').hidden = active;
    $('plane').setAttribute('aria-hidden', String(active));
    player.setAttribute('aria-label', message('original'));
    $('playLabel').textContent = message(!active ? 'play' : player.paused ? 'resume' : 'pause');
    for (const b of frameButtons) {
      b.setAttribute('aria-pressed', String(!active && b.dataset.frame === current?.selected));
    }
  }

  function releasePlayback() {
    if (!current?.playURL) return;
    const url = current.playURL;
    current.playURL = null;
    player.pause();
    player.removeAttribute('src');
    player.load();
    URL.revokeObjectURL(url);
    syncPlayback();
  }

  function playbackFailed() {
    releasePlayback();
    status = { key: 'playbackFailed' };
    refreshStatus();
  }

  async function togglePlayback() {
    if (!current?.file) return;
    if (current.playURL && !player.paused) {
      player.pause();
      syncPlayback();
      return;
    }
    const item = current;
    status = null;
    refreshStatus();
    if (!item.playURL) {
      item.playURL = URL.createObjectURL(item.file);
      player.muted = true;
      player.src = item.playURL;
    }
    const url = item.playURL;
    syncPlayback();
    try {
      await player.play();
    } catch (err) {
      if (item === current && item.playURL === url && err.name !== 'AbortError') {
        playbackFailed();
      }
    }
  }

  function render() {
    const { result, delta, example, name, gray, selected } = current;
    const { report, stats } = result;
    const errors = report.findings.filter(x => x.level === 'error').map(x => x.code);
    $('verdict').textContent = message(report.passed ? 'passed' : 'rejected');
    $('verdict').dataset.outcome = report.passed ? 'pass' : 'reject';
    $('source').textContent = name ?? (example ? message('examples') + ' · ' + label(example) : message('pattern'));
    $('count').textContent = message('samples');
    $('seam').textContent = percent(report.seam_delta, 6);
    const total = Math.round(report.seam_delta * pixels * 255);
    $('ratio').textContent = total.toLocaleString('en-US') + ' / 3,672,000';
    $('limit').textContent = message('upper') + percent(result.seam_max);
    $('motion').textContent = percent(report.motion_delta, 4);
    $('second').textContent = percent(stats.second_delta, 4);
    $('floor').textContent = $('floor2').textContent = message('lower') + percent(result.motion_min);
    for (const [key, ok] of [['seam', report.seam_delta <= result.seam_max],
      ['motion', report.motion_delta >= result.motion_min], ['second', stats.second_delta >= result.motion_min]]) {
      $(key + 'Line').dataset.ok = String(ok);
      if (key !== 'seam') $(key + 'Status').textContent = message(ok ? 'okay' : 'low');
    }
    $('advice').textContent = report.passed ? message('advice') : errors.map(message).join('').trim();
    for (const b of caseButtons) b.setAttribute('aria-pressed', String(Number(b.dataset.delta) === delta));
    for (const b of exampleButtons) b.setAttribute('aria-pressed', String(b.dataset.example === example));
    $('gray').setAttribute('aria-pressed', String(gray));
    showFrame(selected);
  }

  function present(data) {
    const result = JSON.parse(globalThis.framegateScan(data.bytes));
    if (!result || result.count !== samples || result.report.seam_delta == null) {
      throw new Error('incomplete');
    }
    const output = {
      schema: 'framegate.browser-preview.v1',
      scope: 'sampled-motion-and-seam-only',
      cli_replay: false,
      source: { kind: data.kind, example: data.example, synthetic_sum: data.delta == null ? undefined : 55080 + data.delta },
      sampling: {
        width, height, count: samples, format: 'gray8',
        duration_seconds: data.duration,
        seek_targets_seconds: data.seconds,
        frame_indices: [0, result.interior_index, result.count - 1],
      },
      result,
    };
    current = {
      ...data, result, gray: false, selected: 'first',
      indices: { first: 0, peak: result.interior_index, last: result.count - 1 },
    };
    reading = status = null;
    $('raw').textContent = JSON.stringify(result, null, 2);
    $('reportJSON').textContent = JSON.stringify(output, null, 2);
    render();
    work.hidden = $('report').hidden = false;
    refreshStatus();
  }

  function reset(next) {
    reading?.abort();
    reading = null;
    releasePlayback();
    if (current) {
      current.bytes.fill(0);
      current.colors.fill(0);
      current.file = current.name = null;
      current = null;
    }
    syncPlayback();
    work.hidden = $('report').hidden = true;
    $('report').open = false;
    for (const id of ['raw', 'reportJSON', 'source', 'count', 'stamp', 'verdict', 'advice',
      'seam', 'ratio', 'motion', 'second', 'motionStatus', 'secondStatus', 'limit', 'floor', 'floor2']) {
      $(id).textContent = '';
    }
    delete $('verdict').dataset.outcome;
    for (const key of ['motion', 'second', 'seam']) delete $(key + 'Line').dataset.ok;
    for (const canvas of list('canvas')) canvas.getContext('2d').clearRect(0, 0, width, height);
    $('plane').setAttribute('aria-label', message('index'));
    picker.value = '';
    for (const button of [...caseButtons, ...exampleButtons, ...frameButtons, $('gray')]) {
      button.setAttribute('aria-pressed', 'false');
    }
    for (const el of list('.time')) el.textContent = '';
    exportMessage = '';
    status = next;
    refreshStatus();
  }

  function probe(delta) {
    reset(null);
    try {
      present(synthetic(delta));
    } catch {
      reset({ key: 'incomplete', error: true });
    }
  }

  function waitFor(video, event, signal) {
    return new Promise((resolve, reject) => {
      const onReady = () => finish();
      const onError = () => finish(new Error('decode'));
      const onAbort = () => finish(new Error('cancelled'));
      const timeout = setTimeout(() => finish(new Error('timeout')), 8000);
      function finish(error) {
        clearTimeout(timeout);
        video.removeEventListener(event, onReady);
        video.removeEventListener('error', onError);
        signal.removeEventListener('abort', onAbort);
        if (error) reject(error);
        else resolve();
      }
      video.addEventListener(event, onReady);
      video.addEventListener('error', onError);
      signal.addEventListener('abort', onAbort);
      if (signal.aborted) onAbort();
    });
  }

  async function sample(file, signal) {
    if (!file.size || file.size > 100 * 1024 * 1024) throw new Error('size');
    const head = new Uint8Array(await file.slice(0, 12).arrayBuffer());
    signal.throwIfAborted();
    if (String.fromCharCode(...head.slice(4, 8)) !== 'ftyp' &&
        ![0x1a, 0x45, 0xdf, 0xa3].every((x, i) => head[i] === x)) {
      throw new Error('header');
    }
    const video = document.createElement('video');
    video.preload = 'auto';
    video.playsInline = true;
    video.muted = true;
    const url = URL.createObjectURL(file);
    try {
      const ready = waitFor(video, 'loadeddata', signal);
      video.src = url;
      await ready;
      const duration = video.duration;
      if (!Number.isFinite(duration) || duration < 0.5 || duration > 60) throw new Error('duration');
      if (!video.videoWidth || !video.videoHeight || video.videoWidth * video.videoHeight > 33554432) {
        throw new Error('resolution');
      }
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      const bytes = new Uint8Array(pixels * samples);
      const colors = new Uint8ClampedArray(bytes.length * 4);
      const seconds = [];
      for (let i = 0; i < samples; i++) {
        signal.throwIfAborted();
        const time = i * (duration - 0.001) / (samples - 1);
        if (i) {
          const done = waitFor(video, 'seeked', signal);
          video.currentTime = time;
          await done;
          signal.throwIfAborted();
        }
        ctx.drawImage(video, 0, 0, width, height);
        const rgba = ctx.getImageData(0, 0, width, height).data;
        colors.set(rgba, i * pixels * 4);
        grayscale(rgba, bytes, i);
        seconds.push(time);
        status = { key: 'sampling', step: i + 1 };
        refreshStatus();
      }
      return { bytes, colors, seconds, duration };
    } finally {
      video.removeAttribute('src');
      video.load();
      URL.revokeObjectURL(url);
    }
  }

  async function loadVideo(file, example) {
    reset({ key: 'loading' });
    reading = new AbortController();
    const { signal } = reading;
    refreshStatus();
    try {
      const data = await sample(file, signal);
      if (signal.aborted) return;
      if (example) present({ ...data, file, kind: 'bundled-video', example });
      else present({ ...data, file, kind: 'local-video', name: file.name });
    } catch (err) {
      if (signal.aborted) return;
      const known = ['size', 'header', 'decode', 'duration', 'resolution', 'timeout', 'incomplete'];
      reset({ key: known.includes(err.message) ? err.message : 'read', error: true });
    }
  }

  function selectFiles(files) {
    if (files.length === 1) return loadVideo(files[0]);
    reset({ key: 'count', error: true });
  }

  function builtIn(key) {
    const data = Uint8Array.from(atob(examples[key]), c => c.charCodeAt(0));
    return loadVideo(new Blob([data], { type: 'video/mp4' }), key);
  }

  async function copy() {
    if (!current) return;
    const item = current;
    try {
      await navigator.clipboard.writeText($('reportJSON').textContent);
      if (item !== current) return;
      exportMessage = 'copied';
    } catch {
      if (item !== current) return;
      exportMessage = 'manual';
      $('report').open = true;
      $('reportJSON').focus();
      const range = document.createRange();
      range.selectNodeContents($('reportJSON'));
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }
    refreshStatus();
  }

  function save() {
    if (!current) return;
    const link = document.createElement('a');
    const report = new Blob([$('reportJSON').textContent + '\n'], { type: 'application/json' });
    const url = URL.createObjectURL(report);
    try {
      link.href = url;
      link.download = 'framegate-preview.json';
      document.body.append(link);
      link.click();
      exportMessage = 'saving';
      refreshStatus();
    } finally {
      link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
    }
  }

  $('examples').hidden = !exampleButtons.every(b => !!examples[b.dataset.example]);
  for (const b of frameButtons) b.onclick = () => {
    releasePlayback();
    showFrame(b.dataset.frame);
  };
  for (const b of caseButtons) b.onclick = () => probe(Number(b.dataset.delta));
  for (const b of exampleButtons) b.onclick = () => builtIn(b.dataset.example);
  $('language').onclick = () => { english = !english; localize(); };
  $('play').onclick = togglePlayback;
  player.onplay = player.onpause = syncPlayback;
  player.onerror = () => {
    if (current?.playURL && player.error) playbackFailed();
  };
  $('gray').onclick = () => {
    if (!current) return;
    current.gray = !current.gray;
    render();
  };
  $('cancel').onclick = () => { reset({ key: 'cancelled' }); $('open').focus(); };
  $('clear').onclick = () => { reset({ key: 'empty' }); $('open').focus(); };
  $('copy').onclick = copy;
  $('download').onclick = save;
  $('open').onclick = () => picker.click();
  picker.onchange = () => {
    if (picker.files.length) return selectFiles(picker.files);
  };
  const zone = $('dropzone');
  document.addEventListener('dragover', event => {
    if (!event.dataTransfer?.types.includes('Files')) return;
    event.preventDefault();
    zone.dataset.drag = 'true';
  });
  document.addEventListener('dragleave', event => {
    if (!event.relatedTarget) delete zone.dataset.drag;
  });
  document.addEventListener('drop', event => {
    delete zone.dataset.drag;
    if (!event.dataTransfer?.types.includes('Files')) return;
    event.preventDefault();
    return selectFiles(event.dataTransfer.files);
  });
  window.addEventListener('pagehide', () => reset({ key: 'empty' }));
  probe(0);
})();

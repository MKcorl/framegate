(() => {
  'use strict';
  const width = 160, height = 90, pixels = width * height, samples = 30;
  const byId = id => document.getElementById(id);
  const frameButtons = [...document.querySelectorAll('[data-frame]')];
  const caseButtons = [...document.querySelectorAll('[data-delta]')];
  const percent = (x, precision = 1) => (x * 100).toFixed(precision) + '%';
  const notice = byId('notice');
  const target = byId('plane').getContext('2d');
  let current, reading;

  // A synthetic moving test pattern with room for a small positive end offset.
  // Every case has the same first 29 planes. Only one byte of the last differs.
  function synthetic(delta) {
    const raw = new Uint8Array(samples * pixels);
    for (let i = 0; i < samples - 1; i++) {
      const phase = Math.sin(i * Math.PI / (samples - 1)) ** 2;
      for (let y = 0; y < height; y++) {
        for (let x = 0; x < width; x++) {
          const wave = (x + 42 * phase) / 16;
          let tone = 55 + y * 1.6;
          if ((x - 106 + 52 * phase) ** 2 + (y - 27) ** 2 < 18 ** 2) tone = 240;
          for (let layer = 0; layer < 5; layer++) {
            const crest = 39 + 9 * layer + 9 * Math.sin(wave + layer * 1.5)
              + 3 * Math.sin(2 * wave + 3 * layer) + Math.sin(4 * wave - layer);
            if (y >= crest) tone = 116 - 23 * layer + 0.7 * (y - crest);
          }
          raw[i * pixels + y * width + x] = tone;
        }
      }
    }
    const end = (samples - 1) * pixels;
    for (let j = 0; j < pixels; j++) raw[end + j] = raw[j] + (j < 11880 ? 4 : 3);
    raw[end] += delta;
    return raw;
  }

  function showFrame(kind) {
    if (!current) return;
    const index = current.indices[kind];
    const image = target.createImageData(width, height);
    for (let j = 0; j < pixels; j++) {
      const y = current.bytes[index * pixels + j];
      image.data.set([y, y, y, 255], 4 * j);
    }
    target.putImageData(image, 0, 0);
    for (const button of frameButtons) {
      const name = button.dataset.frame;
      button.setAttribute('aria-pressed', String(name === kind));
      button.querySelector('span').textContent = '#' + current.indices[name];
    }
  }

  function present(bytes, name, delta) {
    const result = JSON.parse(globalThis.framegateScan(bytes));
    if (!result || result.count !== samples || result.report.seam_delta == null) {
      throw new Error('取样不完整，未得到画面判定。');
    }
    const { report, stats } = result;
    const errors = report.findings.filter(x => x.level === 'error').map(x => x.code);
    const verdict = byId('verdict');
    verdict.textContent = report.passed ? '画面规则通过' : '画面规则未通过';
    verdict.dataset.outcome = report.passed ? 'pass' : 'reject';
    byId('source').textContent = name;
    byId('count').textContent = result.count + ' 个样本 · 160 × 90';
    byId('seam').textContent = percent(report.seam_delta, 6);
    const total = Math.round(report.seam_delta * pixels * 255);
    byId('ratio').textContent = total.toLocaleString('en-US') + ' / 3,672,000';
    byId('limit').textContent = '上限 ' + percent(result.seam_max) + '（含等号）';
    byId('motion').textContent = percent(report.motion_delta, 4);
    byId('second').textContent = percent(stats.second_delta, 4);
    byId('floor').textContent = percent(result.motion_min);
    const explanations = {
      'frame.seam': '首尾差超过上限，建议检查回到开头时的跳变。',
      'frame.motion': '整体变化不足，局部运动可能未达到全画面阈值。',
      'frame.isolated': '只有一次变化达到下限，请检查闪帧。',
    };
    byId('advice').textContent = report.passed
      ? '采样满足阈值。仍需复看循环节奏与局部跳变。'
      : errors.map(code => explanations[code] || code).join(' ');
    byId('raw').textContent = JSON.stringify(result, null, 2);
    for (const button of caseButtons) {
      button.setAttribute('aria-pressed', String(Number(button.dataset.delta) === delta));
    }
    current = { bytes, indices: { first: 0, peak: result.interior_index, last: result.count - 1 } };
    showFrame('first');
    notice.textContent = '';
    document.querySelector('.work').hidden = false;
  }

  function loading(text) {
    document.querySelector('.work').hidden = true;
    current = null;
    notice.dataset.error = 'false';
    notice.textContent = text;
    byId('raw').textContent = '';
    for (const button of caseButtons) button.setAttribute('aria-pressed', 'false');
  }

  function failure(error) {
    loading('本次没有判定结果。' + error.message);
    notice.dataset.error = 'true';
  }

  function probe(delta) {
    reading?.abort();
    try {
      present(synthetic(delta), '合成灰度测试图', delta);
    } catch (error) {
      failure(error);
    }
  }

  function waitFor(video, event, signal) {
    return new Promise((resolve, reject) => {
      const onReady = () => finish();
      const onError = () => finish(new Error('浏览器无法解码。请尝试兼容的 MP4 或 WebM。'));
      const onAbort = () => finish(new Error('已取消。'));
      const timeout = setTimeout(() => finish(new Error('定位视频超时，请换用其他文件。')), 8000);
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
    if (!file.size || file.size > 100 * 1024 * 1024) throw new Error('请选择 100 MiB 内的非空视频。');
    const head = new Uint8Array(await file.slice(0, 12).arrayBuffer());
    signal.throwIfAborted();
    if (String.fromCharCode(...head.slice(4, 8)) !== 'ftyp' &&
        ![0x1a, 0x45, 0xdf, 0xa3].every((x, i) => head[i] === x)) {
      throw new Error('未识别 MP4、MOV 或 WebM 文件头。');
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
      if (!Number.isFinite(duration) || duration < 0.5 || duration > 60) {
        throw new Error('仅支持时长已知的 0.5–60 秒短片。');
      }
      if (!video.videoWidth || !video.videoHeight || video.videoWidth * video.videoHeight > 33554432) {
        throw new Error('视频尺寸未知或超出预览范围。');
      }
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      const bytes = new Uint8Array(pixels * samples);
      for (let i = 0; i < samples; i++) {
        signal.throwIfAborted();
        notice.textContent = '正在本地取样 ' + (i + 1) + ' / ' + samples;
        if (i) {
          const done = waitFor(video, 'seeked', signal);
          video.currentTime = i * (duration - 0.001) / (samples - 1);
          await done;
        }
        ctx.drawImage(video, 0, 0, width, height);
        const rgba = ctx.getImageData(0, 0, width, height).data;
        for (let j = 0; j < pixels; j++) {
          const p = 4 * j;
          bytes[i * pixels + j] = (54 * rgba[p] + 183 * rgba[p + 1] + 19 * rgba[p + 2] + 128) >> 8;
        }
      }
      return bytes;
    } finally {
      video.removeAttribute('src');
      video.load();
      URL.revokeObjectURL(url);
    }
  }

  for (const button of frameButtons) button.onclick = () => showFrame(button.dataset.frame);
  for (const button of caseButtons) button.onclick = () => probe(Number(button.dataset.delta));
  const picker = byId('videoFile');
  byId('open').onclick = () => picker.click();
  picker.onchange = async () => {
    const file = picker.files[0];
    if (!file) return;
    picker.value = '';
    reading?.abort();
    reading = new AbortController();
    const { signal } = reading;
    loading('正在打开视频…');
    try {
      const bytes = await sample(file, signal);
      if (!signal.aborted) present(bytes, file.name);
    } catch (error) {
      if (!signal.aborted) failure(error);
    }
  };
  probe(0);
})();

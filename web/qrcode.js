/* Minimal dependency-free QR generator (byte mode, ECC level L, versions 1-5).
   Enough for a short LAN URL with an access token; no network requests. */
(function (global) {
  'use strict';

  const EC = {1: 7, 2: 10, 3: 15, 4: 20, 5: 26};
  const DATA = {1: 19, 2: 34, 3: 55, 4: 80, 5: 108};
  const EXP = new Uint8Array(512);
  const LOG = new Uint8Array(256);
  (function () {
    let x = 1;
    for (let i = 0; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x & 0x100) x ^= 0x11D; }
    for (let i = 255; i < 512; i++) EXP[i] = EXP[i - 255];
  })();
  const mul = (a, b) => (a && b) ? EXP[LOG[a] + LOG[b]] : 0;

  function generator(degree) {
    let poly = [1];
    for (let i = 0; i < degree; i++) {
      const next = new Array(poly.length + 1).fill(0);
      for (let j = 0; j < poly.length; j++) { next[j] ^= poly[j]; next[j + 1] ^= mul(poly[j], EXP[i]); }
      poly = next;
    }
    return poly;
  }

  function ecc(data, poly) {
    const result = new Array(poly.length - 1).fill(0);
    for (const byte of data) {
      const factor = byte ^ result[0];
      result.shift(); result.push(0);
      for (let i = 0; i < result.length; i++) result[i] ^= mul(poly[i + 1], factor);
    }
    return result;
  }

  function encode(text) {
    const bytes = Array.from(new TextEncoder().encode(text));
    let version = 0;
    for (let v = 1; v <= 5; v++) {
      if (4 + 8 + bytes.length * 8 <= DATA[v] * 8) { version = v; break; }
    }
    if (!version) throw new Error('QR: ссылка слишком длинная');
    const bits = [];
    const push = (value, length) => { for (let i = length - 1; i >= 0; i--) bits.push((value >>> i) & 1); };
    push(4, 4); push(bytes.length, 8);
    for (const byte of bytes) push(byte, 8);
    const capacity = DATA[version] * 8;
    for (let i = 0; i < Math.min(4, capacity - bits.length); i++) bits.push(0);
    while (bits.length % 8) bits.push(0);
    const data = [];
    for (let i = 0; i < bits.length; i += 8) {
      let value = 0;
      for (let j = 0; j < 8; j++) value = (value << 1) | bits[i + j];
      data.push(value);
    }
    for (let pad = 0; data.length < DATA[version]; pad++) data.push(pad % 2 ? 0x11 : 0xEC);
    return {version, words: data.concat(ecc(data, generator(EC[version])))};
  }

  function matrix(version, words) {
    const size = 17 + 4 * version;
    const modules = Array.from({length: size}, () => new Array(size).fill(0));
    const fixed = Array.from({length: size}, () => new Array(size).fill(false));
    const set = (row, col, dark) => {
      if (row < 0 || col < 0 || row >= size || col >= size) return;
      modules[row][col] = dark ? 1 : 0; fixed[row][col] = true;
    };

    const finder = (row, col) => {
      for (let dy = -1; dy <= 7; dy++) for (let dx = -1; dx <= 7; dx++) {
        const inside = dy >= 0 && dy <= 6 && dx >= 0 && dx <= 6;
        const dark = inside && (dy === 0 || dy === 6 || dx === 0 || dx === 6 ||
          (dy >= 2 && dy <= 4 && dx >= 2 && dx <= 4));
        set(row + dy, col + dx, dark);
      }
    };
    finder(0, 0); finder(0, size - 7); finder(size - 7, 0);
    for (let i = 8; i < size - 8; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
    if (version >= 2) {
      const positions = [6, size - 7];
      for (const row of positions) for (const col of positions) {
        if ((row === 6 && col === 6) || (row === 6 && col === size - 7) || (row === size - 7 && col === 6)) continue;
        for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) {
          set(row + dy, col + dx, Math.max(Math.abs(dy), Math.abs(dx)) !== 1);
        }
      }
    }

    // Format info: ECC level L (01) + mask 0 (000), BCH(15,5), XOR 0x5412.
    // Written before the data so these modules are never used for payload bits.
    const value = 0b01000;
    let rem = value;
    for (let i = 0; i < 10; i++) rem = (rem << 1) ^ ((rem >> 9) * 0x537);
    const format = ((value << 10) | rem) ^ 0x5412;
    const bit = i => (format >>> i) & 1;
    for (let i = 0; i <= 5; i++) set(i, 8, bit(i));
    set(7, 8, bit(6)); set(8, 8, bit(7)); set(8, 7, bit(8));
    for (let i = 9; i < 15; i++) set(8, 14 - i, bit(i));
    for (let i = 0; i < 8; i++) set(8, size - 1 - i, bit(i));
    for (let i = 8; i < 15; i++) set(size - 15 + i, 8, bit(i));
    set(size - 8, 8, true);

    const bits = [];
    for (const word of words) for (let i = 7; i >= 0; i--) bits.push((word >>> i) & 1);
    let index = 0, upward = true;
    for (let right = size - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (let vert = 0; vert < size; vert++) {
        const row = upward ? size - 1 - vert : vert;
        for (let j = 0; j < 2; j++) {
          const col = right - j;
          if (fixed[row][col]) continue;
          modules[row][col] = index < bits.length && bits[index] === 1 ? 1 : 0;
          index++;
        }
      }
      upward = !upward;
    }

    // Fixed mask 0: (row + col) even. Function modules stay untouched.
    for (let row = 0; row < size; row++) for (let col = 0; col < size; col++) {
      if (!fixed[row][col] && (row + col) % 2 === 0) modules[row][col] ^= 1;
    }
    return modules;
  }

  global.qrEncode = encode;
  global.makeQRMatrix = function (text) {
    const encoded = encode(text);
    return matrix(encoded.version, encoded.words);
  };
})(typeof window !== 'undefined' ? window : globalThis);

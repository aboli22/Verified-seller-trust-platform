// حل‌کننده کپچای اثبات کار. باید با apps/core/captcha.py سازگار باشد: SHA-256("salt:nonce") با دست‌کم `bits` بیت صفر ابتدایی.
const enc = new TextEncoder();

export function leadingZeroBits(bytes) {
  let count = 0;
  for (const b of bytes) {
    if (b === 0) { count += 8; continue; }
    count += Math.clz32(b) - 24;
    break;
  }
  return count;
}

export async function solveChallenge(ch, { batch = 512, onProgress } = {}) {
  const subtle = globalThis.crypto && globalThis.crypto.subtle;
  if (!subtle) throw new Error('مرورگر شما از بررسی امنیتی پشتیبانی نمی‌کند (نیاز به HTTPS).');
  let start = 0;
  for (;;) {
    const hashes = await Promise.all(Array.from({ length: batch }, (_, i) => subtle.digest('SHA-256', enc.encode(`${ch.salt}:${start + i}`))));
    for (let i = 0; i < batch; i += 1) {
      if (leadingZeroBits(new Uint8Array(hashes[i])) >= ch.bits) return { ...ch, nonce: start + i };
    }
    start += batch;
    if (onProgress) onProgress(start);
    if (start > 2 ** 40) throw new Error('حل چالش ناموفق بود.');
  }
}

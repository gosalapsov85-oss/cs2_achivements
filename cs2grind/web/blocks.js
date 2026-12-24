// Блок мастерской картинкой: её рисует тот же код, что и поверх игры. Общий для редактора и OBS.
const PICTURE = [600, 200]; // как в overlay/blocks.py

// height и width — функции: размер сцены на странице меняется вместе с окном.
export function placeBlock(img, block, height, width, box = img) {
  if (!img.naturalWidth) return;
  const raw = img.dataset.raw === "1", unit = height() / 1080;
  const scale = raw ? Math.min(PICTURE[0] / img.naturalWidth, PICTURE[1] / img.naturalHeight) * block.size / 100 : 0.5; // образец вдвое плотнее
  const w = img.naturalWidth * scale * unit, h = img.naturalHeight * scale * unit;
  img.style.width = `${w}px`; img.style.height = `${h}px`;
  img.style.opacity = raw ? block.opacity / 100 : "";
  box.style.left = `${block.x * (width() - w)}px`; box.style.top = `${block.y * (height() - h)}px`;
}

let version = 0;
export function showBlock(img, block, height, width, box = img) {
  const raw = block.type === "image" && Boolean(block.file); // гифка должна двигаться
  const src = raw ? `/api/scene/image/${block.file}` : `/api/scene/blocks/${block.id}.png?v=${++version}`;
  const load = new Image();
  img.wanted = src;
  load.onload = () => {
    if (img.wanted !== src) return;
    img.onload = () => placeBlock(img, block, height, width, box);
    img.dataset.raw = raw ? "1" : "";
    if (img.getAttribute("src") === src) img.onload(); else img.src = src;
  };
  load.src = src;
}

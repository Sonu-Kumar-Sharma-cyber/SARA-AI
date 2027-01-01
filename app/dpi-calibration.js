// SARA v7.0 — Multi-Monitor DPI Calibration & Windows Acrylic/Mica Backdrop Helper.
// Ensures SARA's split-blade cursor, spotlight cutouts, and spatial answer cards align
// accurately across mixed DPI scales (100%–200%) and negative monitor coordinates.

function getWindowsBackdropOptions(osRelease = "", isWin = process.platform === "win32") {
  if (!isWin) {
    return { transparent: true, backgroundMaterial: undefined, fallbackGlass: true };
  }
  const parts = String(osRelease || "").split(".").map((n) => parseInt(n, 10) || 0);
  const build = parts[2] || 0;
  // Windows 11 22H2+ (build >= 22621) supports native Mica/Acrylic via Electron backgroundMaterial
  if (build >= 22621) {
    return { transparent: false, backgroundMaterial: "acrylic", fallbackGlass: false };
  }
  // Windows 10 2004+ uses per-pixel transparent composition + CSS backdrop-filter
  return { transparent: true, backgroundMaterial: undefined, fallbackGlass: true };
}

function physicalToLogicalPoint(physX, physY, displays = []) {
  if (!Array.isArray(displays) || displays.length === 0) {
    return { x: Math.round(physX), y: Math.round(physY), scaleFactor: 1, displayId: null };
  }
  for (const d of displays) {
    const sf = Number(d.scaleFactor) > 0 ? Number(d.scaleFactor) : 1;
    const bx = Number(d.bounds?.x || 0);
    const by = Number(d.bounds?.y || 0);
    const bw = Number(d.bounds?.width || 0);
    const bh = Number(d.bounds?.height || 0);
    const pxLeft = bx * sf;
    const pxTop = by * sf;
    const pxRight = (bx + bw) * sf;
    const pxBottom = (by + bh) * sf;
    if (physX >= pxLeft && physX < pxRight && physY >= pxTop && physY < pxBottom) {
      return {
        x: Math.round(bx + (physX - pxLeft) / sf),
        y: Math.round(by + (physY - pxTop) / sf),
        scaleFactor: sf,
        displayId: d.id ?? null,
      };
    }
  }
  // Fallback to primary display scale
  const primary = displays[0];
  const sf = Number(primary.scaleFactor) > 0 ? Number(primary.scaleFactor) : 1;
  return {
    x: Math.round(physX / sf),
    y: Math.round(physY / sf),
    scaleFactor: sf,
    displayId: primary.id ?? null,
  };
}

function clampSpatialCard(anchorX, anchorY, cardW, cardH, viewportW, viewportH, pad = 16) {
  const preferRight = anchorX + 32 + cardW + pad <= viewportW;
  const x = preferRight
    ? Math.min(viewportW - cardW - pad, anchorX + 28)
    : Math.max(pad, anchorX - cardW - 22);
  const y = Math.max(pad, Math.min(viewportH - cardH - pad, anchorY - 12));
  return { x: Math.round(x), y: Math.round(y), side: preferRight ? "right" : "left" };
}

module.exports = {
  getWindowsBackdropOptions,
  physicalToLogicalPoint,
  clampSpatialCard,
};

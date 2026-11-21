import type L from "leaflet";

export type CadastreStatus =
  | "off"
  | "zoom"
  | "loading"
  | "available"
  | "empty"
  | "partial"
  | "error";

type TileStatus = "loading" | "available" | "empty" | "error";

export function monitorCadastre(
  map: L.Map,
  layer: L.TileLayer.WMS,
  notify: (status: CadastreStatus) => void,
): () => void {
  const tiles = new Map<HTMLImageElement, TileStatus>();
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", { willReadFrequently: true });

  function update() {
    const viewport = map.getContainer().getBoundingClientRect();
    const visible = [...tiles].flatMap(([tile, status]) => {
      if (!map.getContainer().contains(tile)) return [];
      const bounds = tile.getBoundingClientRect();
      return bounds.right > viewport.left &&
        bounds.left < viewport.right &&
        bounds.bottom > viewport.top &&
        bounds.top < viewport.bottom
        ? [status]
        : [];
    });
    const available = visible.includes("available");
    const failed = visible.includes("error");
    if (visible.length === 0 || visible.includes("loading")) {
      notify("loading");
    } else if (available) {
      notify(failed ? "partial" : "available");
    } else {
      notify(failed ? "error" : "empty");
    }
  }

  function tileLoaded({ tile }: L.TileEvent) {
    // WMS can return a fully transparent PNG with HTTP 200. Check the alpha pixels
    // rather than treating a successful request as proof of parcel boundaries.
    let status: TileStatus = "error";
    if (context && tile.naturalWidth && tile.naturalHeight) {
      try {
        canvas.width = tile.naturalWidth;
        canvas.height = tile.naturalHeight;
        context.drawImage(tile, 0, 0);
        const { data } = context.getImageData(
          0,
          0,
          canvas.width,
          canvas.height,
        );
        status = "empty";
        for (let alpha = 3; alpha < data.length; alpha += 4) {
          if (data[alpha]) {
            status = "available";
            break;
          }
        }
      } catch {
        // A blocked image or missing CORS header makes pixel verification unavailable.
      }
    }
    tiles.set(tile, status);
  }

  const tileStarted = ({ tile }: L.TileEvent) => tiles.set(tile, "loading");
  const tileFailed = ({ tile }: L.TileEvent) => tiles.set(tile, "error");
  const tileRemoved = ({ tile }: L.TileEvent) => tiles.delete(tile);
  layer.on("loading", update);
  layer.on("tileloadstart", tileStarted);
  layer.on("tileload", tileLoaded);
  layer.on("tileerror", tileFailed);
  layer.on("tileunload", tileRemoved);
  layer.on("load", update);
  map.on("moveend", update);
  notify("loading");
  return () => {
    map.off("moveend", update);
    layer.off("loading", update);
    layer.off("tileloadstart", tileStarted);
    layer.off("tileload", tileLoaded);
    layer.off("tileerror", tileFailed);
    layer.off("tileunload", tileRemoved);
    layer.off("load", update);
  };
}

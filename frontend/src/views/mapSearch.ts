// Use the already configured browser SDK only when the server key has the wrong platform.
let sdk: any;
let finished = false;
export function setMapSearch(value: any) {
  sdk = value;
  finished = true;
}
async function search(
  location: { longitude: number; latitude: number },
  keyword: string,
  type: string,
) {
  for (let n = 0; n < 60 && !finished; n++)
    await new Promise((resolve) => setTimeout(resolve, 100));
  if (!sdk?.PlaceSearch) return [];
  return new Promise<any[]>((resolve) => {
    const timer = setTimeout(() => resolve([]), 6000);
    try {
      const service = new sdk.PlaceSearch({
        type,
        pageSize: 10,
        extensions: "all",
        city: "全国",
        citylimit: false,
      });
      service.searchNearBy(
        keyword,
        [location.longitude, location.latitude],
        type ? 2000 : 3000,
        (status: string, result: any) => {
          clearTimeout(timer);
          resolve(
            status === "complete" && Array.isArray(result?.poiList?.pois)
              ? result.poiList.pois
              : [],
          );
        },
      );
    } catch {
      clearTimeout(timer);
      resolve([]);
    }
  });
}
export async function browserPlaces(
  location: { longitude: number; latitude: number },
  kind: string,
  hint: string,
) {
  const type = kind === "hotel" ? "住宿服务" : "餐饮服务";
  let keyword =
    kind === "hotel"
      ? "酒店"
      : kind === "breakfast"
        ? "早餐"
        : kind === "snack"
          ? "小吃"
          : hint;
  let rows = await search(location, keyword, type);
  if (!rows.length && keyword && kind !== "hotel") {
    keyword = "";
    rows = await search(location, keyword, type);
  }
  const data = rows
    .filter(
      (p) =>
        p?.name &&
        Number.isFinite(p.location?.lng) &&
        Number.isFinite(p.location?.lat),
    )
    .slice(0, 2)
    .map((p) => ({
      name: p.name,
      location: p.location.lng + "," + p.location.lat,
      address: typeof p.address === "string" ? p.address : "",
      distance: /^\d+$/.test(String(p.distance)) ? Number(p.distance) : null,
      rating:
        Number(p.rating) > 0 && Number(p.rating) <= 5 ? Number(p.rating) : null,
    }));
  return { keyword, data };
}
export async function browserPhoto(
  location: { longitude: number; latitude: number },
  name: string,
) {
  const rows = await search(location, name, "");
  const titles = [
    name,
    name + "风景区",
    name + "公园",
    name + "景区",
    name + "风景名胜区",
  ];
  for (const row of rows) {
    if (!titles.includes(row?.name) || !Array.isArray(row.photos)) continue;
    for (const pic of row.photos) {
      const url = pic?.url;
      if (
        typeof url === "string" &&
        /^https:\/\/[\w.-]+\.(?:amap|autonavi)\.com\/\S+$/.test(url)
      )
        return { id: url, url, source: "高德地图" };
    }
  }
  return null;
}

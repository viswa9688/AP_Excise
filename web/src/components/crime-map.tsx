"use client";

import "leaflet/dist/leaflet.css";

import type * as Leaflet from "leaflet";
import { Briefcase, MapPin, Route, Users, X } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { PageHeader } from "@/components/ui/page-header";
import { getCrimeMap } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import {
  KIND_COLOURS,
  KIND_ORDER,
  type CrimeKind,
  type CrimeMapData,
  type MapPoint,
} from "@/lib/crime-map";
import { formatWhen } from "@/lib/dates";

type Base = "light" | "streets" | "humanitarian" | "terrain";
type View = "cases" | "hotspots";

// Open map tiles, no key needed. Every style is OpenStreetMap data and keeps its attribution.
const OSM =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
const BASES: Record<
  Base,
  { url: string; attribution: string; subdomains?: string; className?: string }
> = {
  // The standard map in grey, so the coloured case markers stand out.
  light: {
    url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution: OSM,
    className: "map-tiles-muted",
  },
  streets: { url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png", attribution: OSM },
  humanitarian: {
    url: "https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
    attribution: `${OSM} · Style &copy; <a href="https://www.hotosm.org/">Humanitarian OpenStreetMap Team</a>, hosted by OpenStreetMap France`,
    subdomains: "abc",
  },
  terrain: {
    url: "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
    attribution: `${OSM}, SRTM · Style &copy; <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)`,
    subdomains: "abc",
  },
};

// Andhra Pradesh, for the first view before data arrives.
const AP_CENTRE: [number, number] = [16.5, 80.6];
const HOTSPOT_CELL = 0.05;

export function CrimeMapScreen() {
  const { t, i18n } = useTranslation();
  const router = useRouter();
  const params = useSearchParams();
  const personId = params.get("person") ?? undefined;
  const people = personId ? undefined : (params.get("people") ?? undefined);
  const focused = Boolean(personId || people);
  const [kind, setKind] = useState<CrimeKind | "">("");
  const [year, setYear] = useState<number | "">("");
  const [repeatOnly, setRepeatOnly] = useState(false);
  const [view, setView] = useState<View>("cases");
  const [base, setBase] = useState<Base>("light");
  const [data, setData] = useState<CrimeMapData | null>(null);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [focus, setFocus] = useState<{ lat: number; lng: number; zoom: number } | null>(null);

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let active = true;
    getCrimeMap(token, {
      kind: kind || undefined,
      year: year || undefined,
      repeatOnly,
      personId,
      people,
    })
      .then((result) => {
        if (active) {
          setData(result);
          setError("");
        }
      })
      .catch(() => {
        if (active) {
          setError(t("map.failed"));
        }
      });
    return () => {
      active = false;
    };
  }, [kind, year, repeatOnly, personId, people, t]);

  const selected = useMemo(
    () => data?.points.find((point) => point.id === selectedId) ?? null,
    [data, selectedId],
  );
  const person = data?.person ?? null;

  return (
    <section className="flex flex-col gap-5">
      <PageHeader title={t("map.title")} icon={MapPin} description={t("map.description")} />

      {people ? (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-info-border bg-info px-4 py-3 text-info-foreground">
          <Route aria-hidden="true" className="size-5 shrink-0" />
          <div className="flex min-w-0 flex-1 flex-col">
            <p className="font-semibold">
              {t("map.groupTitle", {
                name: data?.group?.lead ?? "…",
                count: Math.max((data?.group?.names.length ?? 1) - 1, 0),
              })}
            </p>
            {data?.group && data.points.length ? (
              <p className="text-sm">
                {t("map.groupStations", {
                  stations: data.group.stations.join(", "),
                  districts: data.group.districts.join(", "),
                })}
              </p>
            ) : data && !data.points.length ? (
              <p className="text-sm">{t("map.personEmpty")}</p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={() => router.push("/map")}
            className="flex min-h-11 items-center gap-1.5 rounded-lg border border-info-border px-3 text-sm font-semibold hover:bg-card"
          >
            <X aria-hidden="true" className="size-4" />
            {t("map.clearPerson")}
          </button>
        </div>
      ) : personId ? (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-info-border bg-info px-4 py-3 text-info-foreground">
          <Route aria-hidden="true" className="size-5 shrink-0" />
          <div className="flex min-w-0 flex-1 flex-col">
            <p className="font-semibold">{t("map.personTitle", { name: person?.name ?? "…" })}</p>
            {person && person.stations.length ? (
              <p className="text-sm">
                {t("map.personRoute", { stations: person.stations.join(" → ") })}
              </p>
            ) : data && !data.points.length ? (
              <p className="text-sm">{t("map.personEmpty")}</p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={() => router.push("/map")}
            className="flex min-h-11 items-center gap-1.5 rounded-lg border border-info-border px-3 text-sm font-semibold hover:bg-card"
          >
            <X aria-hidden="true" className="size-4" />
            {t("map.clearPerson")}
          </button>
        </div>
      ) : (
        <form
          aria-label={t("map.filters")}
          className="surface flex flex-col gap-4 p-4"
          onSubmit={(event) => event.preventDefault()}
        >
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-sm font-semibold">{t("map.kind")}</legend>
            <div className="flex flex-wrap gap-2">
              <KindChip
                active={kind === ""}
                label={t("map.allKinds")}
                onClick={() => setKind("")}
              />
              {KIND_ORDER.map((item) => (
                <KindChip
                  key={item}
                  active={kind === item}
                  colour={KIND_COLOURS[item]}
                  label={t(`map.kinds.${item}`)}
                  count={kind === "" ? data?.kinds[item] : undefined}
                  onClick={() => setKind(kind === item ? "" : item)}
                />
              ))}
            </div>
          </fieldset>
          <div className="flex flex-wrap items-end gap-4">
            <label className="flex flex-col gap-1.5 text-sm font-semibold">
              {t("map.year")}
              <select
                value={year}
                onChange={(event) => setYear(event.target.value ? Number(event.target.value) : "")}
                className="min-h-11 rounded-lg border border-input bg-card px-3 font-normal"
              >
                <option value="">{t("map.allYears")}</option>
                {(data?.years ?? []).map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex min-h-11 items-center gap-2 text-sm font-medium">
              <input
                type="checkbox"
                checked={repeatOnly}
                onChange={(event) => setRepeatOnly(event.target.checked)}
                className="size-5 accent-[var(--color-primary)]"
              />
              {t("map.repeatOnly")}
            </label>
            <Segmented
              label={t("map.view")}
              value={view}
              options={[
                ["cases", t("map.viewCases")],
                ["hotspots", t("map.viewHotspots")],
              ]}
              onChange={(value) => setView(value as View)}
            />
            <Segmented
              label={t("map.base")}
              value={base}
              options={[
                ["light", t("map.baseLight")],
                ["streets", t("map.baseStreets")],
                ["humanitarian", t("map.baseHumanitarian")],
                ["terrain", t("map.baseTerrain")],
              ]}
              onChange={(value) => setBase(value as Base)}
            />
          </div>
        </form>
      )}

      {error ? (
        <p
          role="alert"
          className="rounded-lg border border-danger-edge bg-danger px-3.5 py-2.5 text-sm font-medium text-danger-foreground"
        >
          {error}
        </p>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex flex-col gap-2">
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {data ? t("map.showing", { count: data.points.length }) : t("map.loading")}
            {data?.unplaced ? ` ${t("map.unplaced", { count: data.unplaced })}` : null}
          </p>
          {data && !focused && !data.points.length ? (
            <p className="rounded-lg border border-info-border bg-info px-3.5 py-2.5 text-sm font-medium text-info-foreground">
              {kind || year || repeatOnly ? t("map.emptyFiltered") : t("map.empty")}
            </p>
          ) : null}
          <div className="surface relative overflow-hidden p-0">
            <MapCanvas
              data={data}
              view={focused ? "cases" : view}
              base={base}
              route={Boolean(personId)}
              selectedId={selectedId}
              focus={focus}
              onSelect={setSelectedId}
              label={t("map.mapLabel")}
            />
            <Legend />
          </div>
        </div>
        <aside className="flex flex-col gap-5">
          <SelectedCase point={selected} language={i18n.language} />
          {!focused && data?.hotspots.length ? (
            <section aria-labelledby="hotspots-title" className="flex flex-col gap-2">
              <h2 id="hotspots-title" className="section-title">
                {t("map.hotspotsTitle")}
              </h2>
              <p className="text-sm text-muted-foreground">{t("map.hotspotsHint")}</p>
              <ol className="flex list-none flex-col gap-1.5 p-0">
                {data.hotspots.map((spot, index) => (
                  <li key={spot.station}>
                    <button
                      type="button"
                      onClick={() => setFocus({ lat: spot.lat, lng: spot.lng, zoom: 12 })}
                      className="surface flex min-h-11 w-full items-center gap-3 p-3 text-start transition-colors hover:border-primary"
                    >
                      <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-secondary text-xs font-bold text-secondary-foreground">
                        {index + 1}
                      </span>
                      <span className="flex min-w-0 flex-1 flex-col">
                        <span className="truncate font-semibold">{spot.station}</span>
                        <span className="text-xs text-muted-foreground">
                          {t("map.hotspotLine", { cases: spot.cases, repeat: spot.repeat_cases })}
                        </span>
                      </span>
                      <span
                        aria-hidden="true"
                        className="size-3 shrink-0 rounded-full"
                        style={{ background: KIND_COLOURS[spot.top_kind] }}
                      />
                    </button>
                  </li>
                ))}
              </ol>
            </section>
          ) : null}
          {focused && data?.points.length ? (
            <section aria-labelledby="route-title" className="flex flex-col gap-2">
              <h2 id="route-title" className="section-title">
                {t("map.textList")}
              </h2>
              <ol className="flex list-none flex-col gap-1.5 p-0">
                {data.points.map((point, index) => (
                  <li key={point.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedId(point.id);
                        setFocus({ lat: point.lat, lng: point.lng, zoom: 13 });
                      }}
                      className="surface flex min-h-11 w-full items-center gap-3 p-3 text-start hover:border-primary"
                    >
                      <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-bold text-primary-foreground">
                        {index + 1}
                      </span>
                      <span className="flex min-w-0 flex-col">
                        <span className="font-semibold">
                          {t("map.crime", { number: point.fir_number })}
                        </span>
                        <span className="text-xs text-muted-foreground">
                          {formatWhen(point.offence_on, i18n.language)} · {point.station}
                        </span>
                      </span>
                    </button>
                  </li>
                ))}
              </ol>
            </section>
          ) : null}
        </aside>
      </div>
    </section>
  );
}

function KindChip({
  active,
  label,
  colour,
  count,
  onClick,
}: {
  active: boolean;
  label: string;
  colour?: string;
  count?: number;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className="flex min-h-11 items-center gap-2 rounded-full border border-border px-3.5 text-sm font-medium transition-colors hover:border-primary aria-pressed:border-primary aria-pressed:bg-primary aria-pressed:text-primary-foreground"
    >
      {colour ? (
        <span
          aria-hidden="true"
          className="size-3 rounded-full ring-2 ring-white"
          style={{ background: colour }}
        />
      ) : null}
      {label}
      {count !== undefined ? <span className="text-xs opacity-75">{count}</span> : null}
    </button>
  );
}

function Segmented({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Array<[string, string]>;
  onChange: (value: string) => void;
}) {
  return (
    <fieldset className="flex flex-col gap-1.5">
      <legend className="mb-1.5 text-sm font-semibold">{label}</legend>
      <div className="flex rounded-lg border border-border p-0.5">
        {options.map(([key, text]) => (
          <button
            key={key}
            type="button"
            aria-pressed={value === key}
            onClick={() => onChange(key)}
            className="min-h-10 rounded-md px-3 text-sm font-medium aria-pressed:bg-secondary aria-pressed:text-secondary-foreground"
          >
            {text}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

function Legend() {
  const { t } = useTranslation();
  return (
    <div className="pointer-events-none absolute start-3 bottom-8 z-[500] flex max-w-[15rem] flex-col gap-1 rounded-lg border border-border bg-card/95 p-3 text-xs shadow-md">
      <p className="font-semibold">{t("map.legend")}</p>
      {KIND_ORDER.slice(0, 4).map((item) => (
        <p key={item} className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="size-3 rounded-full"
            style={{ background: KIND_COLOURS[item] }}
          />
          {t(`map.kinds.${item}`)}
        </p>
      ))}
      <p className="flex items-center gap-2">
        <span
          aria-hidden="true"
          className="size-3 rounded-full border-2 border-slate-900 bg-white"
        />
        {t("map.repeatRing")}
      </p>
    </div>
  );
}

function SelectedCase({ point, language }: { point: MapPoint | null; language: string }) {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="selected-title" aria-live="polite" className="flex flex-col gap-2">
      <h2 id="selected-title" className="section-title">
        {t("map.selectedTitle")}
      </h2>
      {!point ? (
        <p className="surface p-4 text-sm text-muted-foreground">{t("map.selectHint")}</p>
      ) : (
        <div className="surface flex flex-col gap-3 p-4">
          <div className="flex items-start justify-between gap-2">
            <div className="flex flex-col">
              <p className="text-lg font-bold">{t("map.crime", { number: point.fir_number })}</p>
              <p className="text-sm text-muted-foreground">
                {formatWhen(point.offence_on, language)} · {point.station} · {point.district}
              </p>
            </div>
            <span
              aria-hidden="true"
              className="mt-1.5 size-3.5 shrink-0 rounded-full"
              style={{ background: KIND_COLOURS[point.kind] }}
            />
          </div>
          {point.nature ? <p className="text-sm font-medium">{point.nature}</p> : null}
          {point.accused.length ? (
            <div className="flex flex-col gap-1.5">
              <p className="flex items-center gap-1.5 text-sm font-semibold">
                <Users aria-hidden="true" className="size-4" />
                {t("map.accused")}
              </p>
              <ul className="flex list-none flex-col gap-1.5 p-0">
                {point.accused.map(([id, name, cases]) => (
                  <li
                    key={id}
                    className="flex flex-wrap items-center gap-2 rounded-lg bg-surface-raised px-3 py-2"
                  >
                    <Link href={`/people/${id}`} className="font-medium underline">
                      {name}
                    </Link>
                    <span
                      className={
                        cases > 1
                          ? "rounded-full border border-warning-border bg-warning px-2 py-0.5 text-xs font-semibold text-warning-foreground"
                          : "text-xs text-muted-foreground"
                      }
                    >
                      {cases > 1
                        ? `${t("map.repeatBadge")} · ${t("map.accusedCases", { count: cases })}`
                        : t("map.accusedCases", { count: cases })}
                    </span>
                    {cases > 1 ? (
                      <Link
                        href={`/map?person=${id}`}
                        className="flex min-h-11 w-full items-center gap-1.5 text-xs font-semibold text-primary underline"
                      >
                        <Route aria-hidden="true" className="size-3.5" />
                        {t("map.mapPerson")}
                      </Link>
                    ) : null}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <Link
            href={`/cases/${point.id}`}
            className="flex min-h-11 w-fit items-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground"
          >
            <Briefcase aria-hidden="true" className="size-4" />
            {t("map.openCase")}
          </Link>
        </div>
      )}
    </section>
  );
}

function MapCanvas({
  data,
  view,
  base,
  route,
  selectedId,
  focus,
  onSelect,
  label,
}: {
  data: CrimeMapData | null;
  view: View;
  base: Base;
  route: boolean;
  selectedId: string | null;
  focus: { lat: number; lng: number; zoom: number } | null;
  onSelect: (id: string) => void;
  label: string;
}) {
  const element = useRef<HTMLDivElement>(null);
  const [leaflet, setLeaflet] = useState<typeof Leaflet | null>(null);
  const map = useRef<Leaflet.Map | null>(null);
  const tiles = useRef<Leaflet.TileLayer | null>(null);
  const layer = useRef<Leaflet.LayerGroup | null>(null);
  const highlight = useRef<Leaflet.CircleMarker | null>(null);
  const renderer = useRef<Leaflet.Canvas | null>(null);
  const fitted = useRef<string>("");
  const select = useRef(onSelect);

  useEffect(() => {
    select.current = onSelect;
  }, [onSelect]);

  // Leaflet touches window, so it loads only in the browser.
  useEffect(() => {
    let active = true;
    void import("leaflet").then((module) => {
      if (!active || !element.current || map.current) {
        return;
      }
      const L = module.default ?? module;
      map.current = L.map(element.current, { preferCanvas: true, zoomControl: true }).setView(
        AP_CENTRE,
        7,
      );
      renderer.current = L.canvas({ padding: 0.3 });
      layer.current = L.layerGroup().addTo(map.current);
      setLeaflet(L);
    });
    return () => {
      active = false;
      map.current?.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    if (!leaflet || !map.current) {
      return;
    }
    tiles.current?.remove();
    const chosen = BASES[base];
    tiles.current = leaflet
      .tileLayer(chosen.url, {
        attribution: chosen.attribution,
        maxZoom: 18,
        ...(chosen.subdomains ? { subdomains: chosen.subdomains } : {}),
        ...(chosen.className ? { className: chosen.className } : {}),
      })
      .addTo(map.current);
  }, [leaflet, base]);

  useEffect(() => {
    const L = leaflet;
    const group = layer.current;
    if (!L || !group || !map.current || !data) {
      return;
    }
    group.clearLayers();
    const points = data.points;
    if (view === "hotspots") {
      for (const cell of cells(points)) {
        L.circle([cell.lat, cell.lng], {
          renderer: renderer.current ?? undefined,
          radius: Math.min(9000, 700 * Math.sqrt(cell.count)),
          color: KIND_COLOURS[cell.kind],
          weight: 1,
          fillColor: KIND_COLOURS[cell.kind],
          fillOpacity: Math.min(0.75, 0.2 + cell.count / 60),
        })
          .bindTooltip(`${cell.count} · ${cell.station ?? ""}`)
          .addTo(group);
      }
    } else {
      if (route && points.length > 1) {
        L.polyline(
          points.map((point) => [point.lat, point.lng] as [number, number]),
          { color: "#0f172a", weight: 3, opacity: 0.7, dashArray: "6 6" },
        ).addTo(group);
      }
      points.forEach((point, index) => {
        if (route) {
          L.marker([point.lat, point.lng], {
            icon: L.divIcon({
              className: "",
              html: `<span style="display:flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:9999px;background:${KIND_COLOURS[point.kind]};color:#fff;font:700 12px system-ui;border:2px solid #fff;box-shadow:0 1px 4px rgb(0 0 0/.4)">${index + 1}</span>`,
              iconSize: [28, 28],
              iconAnchor: [14, 14],
            }),
            title: point.fir_number,
          })
            .on("click", () => select.current(point.id))
            .addTo(group);
          return;
        }
        L.circleMarker([point.lat, point.lng], {
          renderer: renderer.current ?? undefined,
          radius: point.repeat ? 6 : 4.5,
          color: point.repeat ? "#0f172a" : "#ffffff",
          weight: point.repeat ? 2 : 1,
          fillColor: KIND_COLOURS[point.kind],
          fillOpacity: 0.85,
        })
          .bindTooltip(`${point.fir_number} · ${point.station ?? ""}`)
          .on("click", () => select.current(point.id))
          .addTo(group);
      });
    }
    // Fit to the data once per filter set, not on every redraw.
    const key = `${route}:${points.length}:${points[0]?.id ?? ""}`;
    if (points.length && fitted.current !== key) {
      fitted.current = key;
      const bounds = L.latLngBounds(framed(points).map((point) => [point.lat, point.lng]));
      map.current.fitBounds(bounds, { padding: [30, 30], maxZoom: route ? 12 : 11 });
    }
  }, [leaflet, data, view, route]);

  useEffect(() => {
    highlight.current?.remove();
    const point = data?.points.find((item) => item.id === selectedId);
    if (!leaflet || !map.current || !point) {
      return;
    }
    highlight.current = leaflet
      .circleMarker([point.lat, point.lng], {
        radius: 13,
        color: "#f59e0b",
        weight: 3,
        fill: false,
        interactive: false,
      })
      .addTo(map.current);
  }, [leaflet, data, selectedId]);

  useEffect(() => {
    if (focus && map.current) {
      map.current.flyTo([focus.lat, focus.lng], focus.zoom, { duration: 0.8 });
    }
  }, [focus]);

  return (
    <div
      ref={element}
      role="region"
      aria-label={label}
      className="h-[68vh] min-h-[26rem] w-full bg-muted"
    />
  );
}

function cells(points: MapPoint[]) {
  const grouped = new Map<
    string,
    {
      lat: number;
      lng: number;
      count: number;
      kinds: Map<CrimeKind, number>;
      station: string | null;
    }
  >();
  for (const point of points) {
    const key = `${Math.round(point.lat / HOTSPOT_CELL)}:${Math.round(point.lng / HOTSPOT_CELL)}`;
    const cell = grouped.get(key) ?? {
      lat: 0,
      lng: 0,
      count: 0,
      kinds: new Map(),
      station: point.station,
    };
    cell.lat += point.lat;
    cell.lng += point.lng;
    cell.count += 1;
    cell.kinds.set(point.kind, (cell.kinds.get(point.kind) ?? 0) + 1);
    grouped.set(key, cell);
  }
  return [...grouped.values()].map((cell) => ({
    lat: cell.lat / cell.count,
    lng: cell.lng / cell.count,
    count: cell.count,
    station: cell.station,
    kind: [...cell.kinds.entries()].sort((a, b) => b[1] - a[1])[0][0],
  }));
}

/** The middle of the data, so a few far-off locations do not zoom the map out. */
function framed(points: MapPoint[]): MapPoint[] {
  if (points.length < 20) {
    return points;
  }
  const lats = points.map((point) => point.lat).sort((a, b) => a - b);
  const lngs = points.map((point) => point.lng).sort((a, b) => a - b);
  const low = Math.floor(points.length * 0.025);
  const high = Math.ceil(points.length * 0.975) - 1;
  return points.filter(
    (point) =>
      point.lat >= lats[low] &&
      point.lat <= lats[high] &&
      point.lng >= lngs[low] &&
      point.lng <= lngs[high],
  );
}

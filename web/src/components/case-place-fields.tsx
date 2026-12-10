"use client";

import { LocateFixed } from "lucide-react";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import type { CasePlace } from "@/lib/api";

/** The case's offence date, nature of crime and map position, as typed. */
export type PlaceDraft = {
  offenceOn: string;
  nature: string;
  latitude: string;
  longitude: string;
};

export const EMPTY_PLACE: PlaceDraft = { offenceOn: "", nature: "", latitude: "", longitude: "" };

export function placeDraft(current: {
  offence_on?: string | null;
  nature_of_crime?: string | null;
  latitude?: number | null;
  longitude?: number | null;
}): PlaceDraft {
  return {
    offenceOn: current.offence_on ?? "",
    nature: current.nature_of_crime ?? "",
    latitude: current.latitude == null ? "" : String(current.latitude),
    longitude: current.longitude == null ? "" : String(current.longitude),
  };
}

function coordinate(value: string): number | null {
  const trimmed = value.trim();
  return trimmed ? Number(trimmed) : null;
}

/** Every field, ready to send; empty fields are sent as null. */
export function placeBody(draft: PlaceDraft): Required<CasePlace> {
  return {
    offence_on: draft.offenceOn || null,
    nature_of_crime: draft.nature.trim() || null,
    latitude: coordinate(draft.latitude),
    longitude: coordinate(draft.longitude),
  };
}

/** Only the fields that differ from what the case already holds. */
export function placeChanges(draft: PlaceDraft, saved: PlaceDraft): CasePlace {
  const body = placeBody(draft);
  const before = placeBody(saved);
  const changes: CasePlace = {};
  if (body.offence_on !== before.offence_on) {
    changes.offence_on = body.offence_on;
  }
  if (body.nature_of_crime !== before.nature_of_crime) {
    changes.nature_of_crime = body.nature_of_crime;
  }
  if (body.latitude !== before.latitude || body.longitude !== before.longitude) {
    changes.latitude = body.latitude;
    changes.longitude = body.longitude;
  }
  return changes;
}

function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

export function CasePlaceFields({
  value,
  onChange,
  natures,
}: {
  value: PlaceDraft;
  onChange: (next: PlaceDraft) => void;
  natures: string[];
}) {
  const { t } = useTranslation();
  const listId = useId();
  const [locating, setLocating] = useState(false);
  const [locateError, setLocateError] = useState("");
  const needsPair = Boolean(value.latitude.trim() || value.longitude.trim());

  function locate() {
    if (!("geolocation" in navigator)) {
      setLocateError(t("cases.locationFailed"));
      return;
    }
    setLocating(true);
    setLocateError("");
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocating(false);
        onChange({
          ...value,
          latitude: position.coords.latitude.toFixed(6),
          longitude: position.coords.longitude.toFixed(6),
        });
      },
      () => {
        setLocating(false);
        setLocateError(t("cases.locationFailed"));
      },
      { enableHighAccuracy: true, timeout: 10000 },
    );
  }

  return (
    <>
      <label className="flex flex-col gap-1.5 text-sm font-semibold">
        {t("cases.offenceOn")} ({t("cases.optional")})
        <input
          type="date"
          className="field"
          max={today()}
          value={value.offenceOn}
          onChange={(event) => onChange({ ...value, offenceOn: event.target.value })}
        />
      </label>
      <label className="flex flex-col gap-1.5 text-sm font-semibold">
        {t("cases.natureOfCrime")} ({t("cases.optional")})
        <input
          className="field"
          list={listId}
          value={value.nature}
          onChange={(event) => onChange({ ...value, nature: event.target.value })}
        />
        <span className="text-xs font-normal text-muted-foreground">{t("cases.natureHint")}</span>
        <datalist id={listId}>
          {natures.map((nature) => (
            <option key={nature} value={nature} />
          ))}
        </datalist>
      </label>
      <fieldset className="grid gap-3">
        <legend className="mb-1.5 text-sm font-semibold">
          {t("cases.location")} ({t("cases.optional")})
        </legend>
        <p className="text-xs text-muted-foreground">{t("cases.locationHint")}</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            {t("cases.latitude")}
            <input
              type="number"
              inputMode="decimal"
              step="any"
              min={-90}
              max={90}
              className="field"
              value={value.latitude}
              required={needsPair}
              onChange={(event) => onChange({ ...value, latitude: event.target.value })}
            />
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            {t("cases.longitude")}
            <input
              type="number"
              inputMode="decimal"
              step="any"
              min={-180}
              max={180}
              className="field"
              value={value.longitude}
              required={needsPair}
              onChange={(event) => onChange({ ...value, longitude: event.target.value })}
            />
          </label>
        </div>
        <Button
          type="button"
          variant="outline"
          className="h-11 min-h-11 w-fit gap-2 px-4"
          onClick={locate}
          disabled={locating}
        >
          <LocateFixed aria-hidden="true" />
          {locating ? t("cases.locating") : t("cases.useMyLocation")}
        </Button>
        {locateError ? (
          <p role="alert" className="text-sm">
            {locateError}
          </p>
        ) : null}
      </fieldset>
    </>
  );
}

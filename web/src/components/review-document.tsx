"use client";

import type { PDFDocumentProxy } from "pdfjs-dist";
import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import { useTranslation } from "react-i18next";

import { getDocumentFile } from "@/lib/api";
import { fieldLabel } from "@/lib/documents";
import {
  boxStyle,
  fieldDomId,
  sourceDomId,
  textPieces,
  type ReviewField,
  type ReviewView,
} from "@/lib/review";

type Props = {
  id: string;
  token: string;
  review: ReviewView;
  selected: string | null;
  onSelect: (path: string) => void;
  textRootRef: RefObject<HTMLDivElement | null>;
};

export function ReviewDocument({ id, token, review, selected, onSelect, textRootRef }: Props) {
  const { t } = useTranslation();
  const [fileUrl, setFileUrl] = useState<string | null>(null);
  const [pageError, setPageError] = useState(false);
  const failPage = useCallback(() => setPageError(true), []);

  useEffect(() => {
    let url = "";
    let cancelled = false;
    void getDocumentFile(token, id)
      .then((blob) => {
        if (cancelled) {
          return;
        }
        url = URL.createObjectURL(blob);
        setFileUrl(url);
      })
      .catch(() => {
        if (!cancelled) {
          setPageError(true);
        }
      });
    return () => {
      cancelled = true;
      if (url) {
        URL.revokeObjectURL(url);
      }
    };
  }, [id, token]);

  const modeKey =
    review.highlight_mode === "boxes"
      ? "review.highlightBoxes"
      : review.highlight_mode === "page_text"
        ? "review.highlightPage"
        : "review.highlightText";
  const image = review.content_type.startsWith("image/");

  return (
    <section aria-labelledby="review-original" className="surface p-5">
      <h2 id="review-original" className="section-title">
        {t("review.original")}
      </h2>
      <p className="mt-2 max-w-prose text-sm text-muted-foreground">{t(modeKey)}</p>
      {pageError ? <p className="mt-3">{t("review.pageFailed")}</p> : null}
      {fileUrl && image ? (
        <ImagePage
          url={fileUrl}
          fields={review.fields}
          selected={selected}
          onSelect={onSelect}
          onError={failPage}
        />
      ) : null}
      {fileUrl && !image ? (
        <PdfPages
          url={fileUrl}
          fields={review.fields}
          selected={selected}
          onSelect={onSelect}
          onError={failPage}
        />
      ) : null}
      <h3 className="eyebrow mt-6">{t("review.listTitle")}</h3>
      <div
        ref={textRootRef}
        className="mt-2 max-h-[32rem] max-w-full overflow-y-auto rounded-lg border border-border bg-surface-raised p-4 leading-relaxed whitespace-pre-wrap"
      >
        {textPieces(review.ocr_text, review.fields).map((piece) =>
          piece.path ? (
            <a
              key={`${piece.path}-${piece.start}`}
              id={
                piece.start === sourceStart(review.fields, piece.path)
                  ? sourceDomId(piece.path)
                  : undefined
              }
              href={`#${fieldDomId(piece.path)}`}
              className={
                selected === piece.path
                  ? "bg-primary/20 ring-ring rounded-sm ring-2"
                  : "bg-muted rounded-sm"
              }
              aria-current={selected === piece.path ? "true" : undefined}
              onClick={(event) => {
                event.preventDefault();
                onSelect(piece.path as string);
              }}
            >
              {piece.text}
            </a>
          ) : (
            <span key={`text-${piece.start}`}>{piece.text}</span>
          ),
        )}
      </div>
    </section>
  );
}

function sourceStart(fields: ReviewField[], path: string): number | null {
  return fields.find((field) => field.path === path)?.start_offset ?? null;
}

function ImagePage({
  url,
  fields,
  selected,
  onSelect,
  onError,
}: {
  url: string;
  fields: ReviewField[];
  selected: string | null;
  onSelect: (path: string) => void;
  onError: () => void;
}) {
  const [size, setSize] = useState({ width: 0, height: 0 });
  return (
    <div className="relative mt-4 max-w-full">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={url}
        alt=""
        className="h-auto max-w-full"
        onLoad={(event) =>
          setSize({
            width: event.currentTarget.naturalWidth,
            height: event.currentTarget.naturalHeight,
          })
        }
        onError={onError}
      />
      <BoxLayer fields={fields} selected={selected} onSelect={onSelect} size={size} page={1} />
    </div>
  );
}

function PdfPages({
  url,
  fields,
  selected,
  onSelect,
  onError,
}: {
  url: string;
  fields: ReviewField[];
  selected: string | null;
  onSelect: (path: string) => void;
  onError: () => void;
}) {
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const bytes = new Uint8Array(await (await fetch(url)).arrayBuffer());
        const pdfjs = await import("pdfjs-dist");
        pdfjs.GlobalWorkerOptions.workerSrc = new URL(
          "pdfjs-dist/build/pdf.worker.min.mjs",
          import.meta.url,
        ).toString();
        const loaded = await pdfjs.getDocument({ data: bytes }).promise;
        if (!cancelled) {
          setPdf(loaded);
        }
      } catch {
        if (!cancelled) {
          onError();
        }
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [onError, url]);

  if (!pdf) {
    return null;
  }
  return (
    <div className="mt-4 grid gap-4">
      {Array.from({ length: pdf.numPages }, (_, index) => (
        <PdfPageView
          key={index + 1}
          pdf={pdf}
          pageNumber={index + 1}
          fields={fields}
          selected={selected}
          onSelect={onSelect}
          onError={onError}
        />
      ))}
    </div>
  );
}

function PdfPageView({
  pdf,
  pageNumber,
  fields,
  selected,
  onSelect,
  onError,
}: {
  pdf: PDFDocumentProxy;
  pageNumber: number;
  fields: ReviewField[];
  selected: string | null;
  onSelect: (path: string) => void;
  onError: () => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    let cancelled = false;
    void pdf.getPage(pageNumber).then(async (page) => {
      const viewport = page.getViewport({ scale: 1.25 });
      const points = page.getViewport({ scale: 1 });
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      const context = canvas.getContext("2d");
      if (!context || cancelled) {
        return;
      }
      try {
        await page.render({ canvas, canvasContext: context, viewport }).promise;
        if (!cancelled) {
          setSize({ width: points.width, height: points.height });
        }
      } catch {
        if (!cancelled) {
          onError();
        }
      }
    });
    return () => {
      cancelled = true;
    };
  }, [onError, pageNumber, pdf]);

  return (
    <div className="relative max-w-full">
      <canvas ref={canvasRef} className="h-auto max-w-full" />
      <BoxLayer
        fields={fields}
        selected={selected}
        onSelect={onSelect}
        size={size}
        page={pageNumber}
      />
    </div>
  );
}

function BoxLayer({
  fields,
  selected,
  onSelect,
  size,
  page,
}: {
  fields: ReviewField[];
  selected: string | null;
  onSelect: (path: string) => void;
  size: { width: number; height: number };
  page: number;
}) {
  const { t } = useTranslation();
  return (
    <>
      {fields.map((field) => {
        if (field.page !== page || field.review_state === "removed") {
          return null;
        }
        const style = boxStyle(field.box, size.width, size.height);
        if (!style) {
          return null;
        }
        return (
          <button
            key={field.path}
            type="button"
            className={
              selected === field.path
                ? "bg-primary/30 ring-ring absolute ring-2"
                : "bg-primary/20 absolute"
            }
            style={style}
            aria-pressed={selected === field.path}
            aria-label={fieldLabel(field.path, t)}
            onClick={() => onSelect(field.path)}
          />
        );
      })}
    </>
  );
}

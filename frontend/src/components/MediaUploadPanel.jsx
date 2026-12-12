import { useState } from "react";

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function MediaUploadPanel({
  t,
  kind, // "image" | "video"
  file,
  previewUrl,
  mediaMeta,
  onMediaMeta,
  onSelectFile,
  caption,
  onChangeCaption,
}) {
  const [dragOver, setDragOver] = useState(false);
  const inputId = `${kind}-upload`;
  const accept = kind === "video" ? "video/*" : "image/*";
  const dropTitle = kind === "video" ? t.videoDropTitle : t.imageDropTitle;
  const dropSub = kind === "video" ? t.videoDropSub : t.imageDropSub;

  return (
    <section
      className="panel"
      id={`panel-${kind}`}
      role="tabpanel"
      aria-labelledby={`tab-${kind}`}
    >
      <div
        className={`dropzone ${dragOver ? "drag-over" : ""} ${previewUrl ? "has-preview" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          const dropped = e.dataTransfer.files?.[0];
          if (dropped) onSelectFile(dropped);
        }}
      >
        {previewUrl ? (
          <div className="preview-box">
            {kind === "video" ? (
              <video
                src={previewUrl}
                controls
                className="preview-video"
                aria-label={file?.name ? `Preview of ${file.name}` : "Selected video preview"}
                onLoadedMetadata={(e) => {
                  const v = e.currentTarget;
                  const dur = Number.isFinite(v.duration) ? `${v.duration.toFixed(1)}s` : "";
                  const dims = v.videoWidth && v.videoHeight ? `${v.videoWidth}×${v.videoHeight}` : "";
                  onMediaMeta([dims, dur].filter(Boolean).join(" • "));
                }}
              />
            ) : (
              <img
                src={previewUrl}
                alt={file?.name ? `Preview of ${file.name}` : "Selected image preview"}
                className="preview-img"
                onLoad={(e) => {
                  onMediaMeta(`${e.currentTarget.naturalWidth}×${e.currentTarget.naturalHeight} px`);
                }}
              />
            )}
            <div className="preview-meta">
              <div className="preview-info">
                <strong className="file-name">{file.name}</strong>
                <span className="file-stats">
                  {formatBytes(file.size)}
                  {mediaMeta ? ` • ${mediaMeta}` : ""}
                </span>
              </div>
              <button
                type="button"
                className="ghost small"
                onClick={() => onSelectFile(null)}
              >
                {t.removeFile}
              </button>
            </div>
          </div>
        ) : (
          <label className="dropzone-label" htmlFor={inputId}>
            <span className="dropzone-title">{dropTitle}</span>
            <span className="dropzone-sub">{dropSub}</span>
            <input
              id={inputId}
              type="file"
              accept={accept}
              className="sr-only"
              onChange={(e) => onSelectFile(e.target.files?.[0] || null)}
            />
          </label>
        )}
      </div>

      <label className="field-label" htmlFor={`caption-input-${kind}`}>
        {t.captionLabel}
      </label>
      <textarea
        id={`caption-input-${kind}`}
        rows={3}
        placeholder={t.captionPlaceholder}
        value={caption}
        onChange={(e) => onChangeCaption(e.target.value)}
      />
    </section>
  );
}

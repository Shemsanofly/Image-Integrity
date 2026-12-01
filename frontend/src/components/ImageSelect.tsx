import type { ImageSummary } from "../types/api";
import { shortHash } from "../lib/format";
import { inputClass } from "./ui";

interface Props {
  id: string;
  images: ImageSummary[];
  value: string;
  onChange: (id: string) => void;
  placeholder?: string;
  excludeId?: string;
  required?: boolean;
}

export function ImageSelect({ id, images, value, onChange, placeholder = "Select a registered image", excludeId, required }: Props) {
  return (
    <select id={id} className={inputClass} value={value} required={required} onChange={(e) => onChange(e.target.value)}>
      <option value="">{placeholder}</option>
      {images
        .filter((img) => img.id !== excludeId)
        .map((img) => (
          <option key={img.id} value={img.id}>
            {img.original_filename} · {img.image_format} {img.width}×{img.height} · {shortHash(img.sha256, 10)}
          </option>
        ))}
    </select>
  );
}

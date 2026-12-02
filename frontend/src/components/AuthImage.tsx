import { useEffect, useState, type ImgHTMLAttributes } from "react";
import { fetchBlob, readToken } from "../services/api";

/**
 * <img> for files served by the API. Browsers do not send bearer tokens for <img src>, so when a token is
 * stored the file is fetched with it and shown from an object URL; otherwise the URL is used directly.
 */
export function AuthImage({ src, alt, ...rest }: ImgHTMLAttributes<HTMLImageElement> & { src: string; alt: string }) {
  const token = readToken();
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!token) return;
    let active = true;
    let url: string | null = null;
    setFailed(false);
    fetchBlob(src)
      .then((blob) => {
        if (!active) return;
        url = URL.createObjectURL(blob);
        setObjectUrl(url);
      })
      .catch(() => active && setFailed(true));
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [src, token]);

  if (!token) return <img src={src} alt={alt} {...rest} />;
  if (failed) return <span className="text-xs text-slate-500">Image not available to this role.</span>;
  return objectUrl ? <img src={objectUrl} alt={alt} {...rest} /> : <span className={rest.className} aria-busy="true" />;
}

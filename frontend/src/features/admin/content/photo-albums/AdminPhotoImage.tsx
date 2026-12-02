import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { adminRequest } from "@/lib/api/adminApi";
import { adminPhotoUrl } from "@/lib/photos/albumPhotos";
import { queryKeys } from "@/lib/query/queryKeys";
import { m } from "@/paraglide/messages";

function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

/**
 * A photo of an album as the admin sees it, published or not (#1807). The photo route of the admin needs the
 * session's `Authorization` header, which an `<img src>` cannot send, so the image is fetched with the admin's
 * request helper and shown from a data URL (no object URL to revoke). It is only fetched once the tile scrolls near the viewport, so a long
 * album does not load every thumbnail at once.
 */
export function AdminPhotoImage({
  url,
  alt,
  className,
}: {
  url: string;
  alt: string;
  className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [near, setNear] = useState(typeof IntersectionObserver === "undefined");
  const trusted = adminPhotoUrl(url);

  useEffect(() => {
    const element = box.current;
    if (near || !element) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setNear(true);
          observer.disconnect();
        }
      },
      { rootMargin: "200px" },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [near]);

  const image = useQuery({
    queryKey: queryKeys.admin.albumPhotoImage(url),
    queryFn: async () =>
      blobToDataUrl(await (await adminRequest(url, {}, m.admin_error_load_data())).blob()),
    enabled: near && trusted !== null,
    staleTime: Number.POSITIVE_INFINITY,
    gcTime: 5 * 60 * 1000,
    retry: false,
  });

  return (
    <div ref={box} className={className}>
      {image.data && <img src={image.data} alt={alt} className="size-full object-cover" />}
    </div>
  );
}

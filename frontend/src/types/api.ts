// Types mirroring the backend Pydantic schemas (backend/app/schemas/image.py).

export interface TrustedReference {
  id: string;
  sha256: string;
  canonical_record: string;
  digital_signature: string;
  signing_key_id: string;
  signature_algorithm: string;
  created_at: string;
}

export interface ImageSummary {
  id: string;
  original_filename: string;
  sha256: string;
  file_size: number;
  mime_type: string;
  image_format: string;
  width: number;
  height: number;
  registered_at: string;
}

export interface ImageDetail extends ImageSummary {
  trusted_reference: TrustedReference | null;
  version_count: number;
}

export interface ImageRegistration {
  image: ImageSummary;
  trusted_reference: TrustedReference;
  declared_content_type: string | null;
  extension_matches_content: boolean;
}

export interface ImageList {
  items: ImageSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface ImageVersion {
  id: string;
  original_image_id: string;
  experiment_id: string | null;
  sha256: string;
  file_size: number;
  image_format: string | null;
  is_decodable: boolean;
  created_at: string;
  attack_type: string | null;
  operation: string | null;
  execution_status: string | null;
  content_url: string | null;
}

export interface Health {
  status: string;
  app_name: string;
  signing_key_id: string;
  auth_enabled: boolean;
  exiftool_available: boolean;
}

export interface PublicKey {
  algorithm: string;
  key_id: string;
  public_key_pem: string;
}

export interface ApiErrorBody {
  error: { code: string; message: string; details: Record<string, unknown> };
}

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
  /** null for the defender role: attack versions are offensive information */
  version_count: number | null;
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

// --- Offensive module ------------------------------------------------------------------------------------

export type JsonSchema = {
  type?: string | string[];
  title?: string;
  description?: string;
  default?: unknown;
  enum?: unknown[];
  const?: unknown;
  format?: string;
  minimum?: number;
  maximum?: number;
  exclusiveMinimum?: number;
  exclusiveMaximum?: number;
  minLength?: number;
  maxLength?: number;
  pattern?: string;
  minItems?: number;
  maxItems?: number;
  items?: JsonSchema;
  anyOf?: JsonSchema[];
  $ref?: string;
  properties?: Record<string, JsonSchema>;
  required?: string[];
  $defs?: Record<string, JsonSchema>;
};

export interface AttackOperation {
  name: string;
  title: string;
  description: string;
  reencodes_pixels: boolean;
  parameters_schema: JsonSchema;
}

export interface AttackCategory {
  category: string;
  title: string;
  endpoint: string;
  operations: AttackOperation[];
}

export interface AttackCatalog {
  categories: AttackCategory[];
  exiftool_available: boolean;
  notes: string[];
}

export type ExecutionStatus = "SUCCESS" | "CORRUPTED_OUTPUT" | "FAILED";

export interface ExperimentOutput {
  version_id: string;
  sha256: string;
  file_size: number;
  image_format: string | null;
  is_decodable: boolean;
  download_url: string;
}

export interface Experiment {
  id: string;
  original_image_id: string;
  replacement_image_id: string | null;
  attack_type: string;
  operation: string;
  parameters: Record<string, unknown>;
  original_sha256: string;
  modified_sha256: string | null;
  hash_changed: boolean | null;
  execution_status: ExecutionStatus;
  error_message: string | null;
  result_details: Record<string, unknown>;
  created_at: string;
  output: ExperimentOutput | null;
}

export interface ExperimentList {
  items: Experiment[];
  total: number;
  limit: number;
  offset: number;
}

// --- Defensive module ------------------------------------------------------------------------------------

export type Classification = "AUTHENTIC" | "MODIFIED" | "UNKNOWN" | "REFERENCE_UNTRUSTED" | "INVALID_FILE";

export interface MetadataSummary {
  exif?: Record<string, string>;
  text?: Record<string, string>;
  icc_profile_bytes?: number | null;
  xmp_bytes?: number | null;
  dpi?: number[] | null;
}

export interface PixelStats {
  available: boolean;
  reason?: string;
  total_pixels?: number;
  differing_pixels?: number;
  differing_percent?: number;
  significant_threshold?: number;
  significant_pixels?: number;
  significant_percent?: number;
  mean_absolute_difference?: number;
  max_channel_difference?: number;
  changed_region?: number[] | null;
}

export interface MetadataDiff {
  added: Record<string, string>;
  removed: Record<string, string>;
  changed: Record<string, { reference: string; submitted: string }>;
  unchanged_count: number;
  identical: boolean;
}

export interface VerificationDetails {
  classification: Classification;
  explanation: string;
  submitted: {
    filename: string;
    sha256: string;
    file_size: number;
    valid: boolean;
    format: string | null;
    mime_type: string | null;
    width: number | null;
    height: number | null;
    mode: string | null;
    frames: number | null;
    perceptual_hash: string | null;
    metadata: MetadataSummary | null;
    validation_error: { code: string; message: string; reason?: string } | null;
  };
  reference: {
    image_id: string;
    original_filename: string;
    resolution: "explicit" | "registered_sha256_match" | "lab_version";
    experiment_ids: string[] | null;
    format: string;
    width: number;
    height: number;
    file_size: number;
    registered_at: string;
  } | null;
  signature: {
    status: string;
    trusted?: boolean;
    reasons: string[];
    signing_key_id?: string | null;
    stored_original_intact?: boolean | null;
  };
  hash_comparison: {
    submitted_sha256: string;
    signed_reference_sha256: string | null;
    match: boolean;
    compared_against: string | null;
  } | null;
  matches_other_registered_image?: { image_id: string; original_filename: string; note: string };
  comparison: {
    available: boolean;
    reason?: string;
    same_format?: boolean | null;
    same_dimensions?: boolean | null;
    size_difference_bytes?: number;
    perceptual_distance?: number | null;
    perceptual_similarity_threshold?: number;
    metadata_differences?: MetadataDiff;
    pixels?: PixelStats;
    difference_image_available?: boolean;
  };
  similar_registered_images: { image_id: string; original_filename: string; perceptual_distance: number }[];
  notes: string[];
  lab_records_used?: boolean;
  timing?: { hash_ms: number; total_ms: number };
}

export interface Verification {
  id: string;
  classification: Classification;
  explanation: string;
  signature_status: "VALID" | "INVALID" | "NOT_CHECKED";
  submitted_filename: string;
  submitted_sha256: string | null;
  submitted_file_size: number | null;
  reference_image_id: string | null;
  processing_time_ms: number | null;
  verified_at: string;
  details: VerificationDetails;
  links: { submission: string; reference_content: string | null; difference_image: string | null };
}

export interface VerificationList {
  items: Verification[];
  total: number;
  limit: number;
  offset: number;
}

export interface ReferenceCheck {
  image_id: string;
  trusted: boolean;
  signature_status: string;
  reasons: string[];
  signing_key_id: string | null;
  trusted_key_id: string;
  signed_record: Record<string, unknown> | null;
  stored_original_intact: boolean | null;
  checked_at: string;
}

// --- Reports / system ------------------------------------------------------------------------------------

export interface CategoryStats {
  category: string;
  title: string;
  total: number;
  success: number;
  corrupted_output: number;
  failed: number;
}

export interface ActivityItem {
  id: number;
  event_type: string;
  entity_id: string | null;
  description: string;
  created_at: string;
}

/** Sections the caller's role may not see are null (role separation). */
export interface Summary {
  generated_at: string;
  scope: { attacks: boolean; defense: boolean };
  totals: {
    registered_images: number;
    image_versions: number | null;
    attack_experiments: number | null;
    verification_attempts: number | null;
  };
  verification_classifications: Record<Classification, number> | null;
  signature_statuses: Record<string, number> | null;
  experiment_statuses: Record<ExecutionStatus, number> | null;
  attack_categories: CategoryStats[] | null;
  recent_activity: ActivityItem[];
  notes: string[];
}

export interface SystemInfo {
  app_name: string;
  api_version: string;
  schema_version: number;
  environment: string;
  auth_enabled: boolean;
  signing_algorithm: string;
  signing_key_id: string;
  hash_algorithm: string;
  supported_formats: string[];
  max_upload_bytes: number;
  max_image_pixels: number;
  max_attack_output_bytes: number;
  decode_timeout_seconds: number;
  decode_memory_limit_mb: number;
  exiftool_available: boolean;
}

export interface WhoAmI {
  auth_enabled: boolean;
  authenticated: boolean;
  role: "admin" | "attacker" | "defender" | "lab" | null;
  attacker_workspace: boolean;
  defender_workspace: boolean;
  overview: boolean;
  /** false in local-lab mode: workspaces are separated in the interface only */
  roles_enforced: boolean;
}

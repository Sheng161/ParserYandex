export type ViewName = "new" | "results" | "history" | "api" | "settings";
export type JobSource = "yandex" | "two_gis" | "both";
export type JobStatus =
  | "queued"
  | "running"
  | "paused"
  | "action_required"
  | "completed"
  | "canceled"
  | "failed";

export interface SearchFilters {
  no_site: boolean;
  require_phone: boolean;
  require_email: boolean;
  require_social: boolean;
  open_now: boolean;
  min_rating: number | null;
  min_reviews: number | null;
}

export interface JobCreate {
  source: JobSource;
  city: string;
  category: string;
  limit: number;
  filters: SearchFilters;
}

export interface JobSnapshot extends JobCreate {
  id: string;
  status: JobStatus;
  progress: number;
  processed: number;
  leads: number;
  duplicates: number;
  errors: number;
  message: string;
  created_at: string;
  updated_at: string;
}

export interface CompanyRecord {
  source: string;
  source_id: string;
  name: string;
  category: string;
  categories: string[];
  address: string;
  city: string;
  phones: string[];
  emails: string[];
  website: string | null;
  socials: Record<string, string>;
  rating: number | null;
  reviews: number | null;
  hours: string | null;
  latitude: number | null;
  longitude: number | null;
  map_url: string;
  collected_at: string;
}

export interface AppConfig {
  demo_mode: boolean;
  browser_mode: string;
  browser_launch_available: boolean;
  api_key_configured: boolean;
  storage: string;
}

export interface BrowserLaunchResponse {
  status: "opened" | "already_open";
  message: string;
}

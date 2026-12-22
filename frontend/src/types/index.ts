// 类型定义

export interface Location {
  longitude: number;
  latitude: number;
}

export interface Attraction {
  name: string;
  address: string;
  location: Location;
  visit_duration: number;
  description: string;
  category?: string;
  rating?: number;
  image_url?: string;
  ticket_price?: number;
}

export interface Meal {
  type: "breakfast" | "lunch" | "dinner" | "snack";
  name: string;
  address?: string;
  location?: Location;
  description?: string;
  estimated_cost?: number;
}

export interface Hotel {
  name: string;
  address: string;
  location?: Location;
  price_range: string;
  rating: string;
  distance: string;
  type: string;
  estimated_cost?: number;
}

export interface Budget {
  total_attractions: number;
  total_hotels: number;
  total_meals: number;
  total_transportation: number;
  total: number;
}

export interface DayPlan {
  date: string;
  day_index: number;
  description: string;
  transportation: string;
  accommodation: string;
  hotel?: Hotel;
  attractions: Attraction[];
  meals: Meal[];
}

export interface WeatherMeta {
  checked_at: string;
  issues: string[];
  outside: string[];
  changes?: Record<string, string>;
  stale?: string[];
}
export interface WeatherInfo {
  source?: "amap" | "open-meteo";
  condition?: string | null;
  high?: number | null;
  low?: number | null;
  date: string;
  day_weather: string;
  night_weather: string;
  day_temp: number | null;
  night_temp: number | null;
  wind_direction: string;
  wind_power: string;
}

export interface Trace {
  stage: string;
  label: string;
  state: string;
  detail: string;
  ms: number;
}
interface Counts {
  input: number | null;
  output: number | null;
  total: number | null;
  ms: number;
}
export interface Usage extends Counts {
  request_id: string;
  operation: string;
  missing: number;
  calls: (Counts & { role: string; ok: boolean })[];
}
export interface Guide {
  match_reason?: string | null;
  title: string;
  source: string;
  url: string;
  city: string;
  aliases: string[];
  checked: string;
  note: string;
  closed?: number | null;
  kind: string;
}
export interface TripPlan {
  guides?: Guide[];
  day_guides?: Record<number, Guide[]>;
  weather_meta?: WeatherMeta | null;
  usage?: Usage | null;
  revisionUsage?: Usage[];
  changes?: Record<number, string[]>;
  originalPreferences?: string;
  budget_limit?: number | null;
  trace?: Trace[];
  city: string;
  start_date: string;
  end_date: string;
  days: DayPlan[];
  weather_info: WeatherInfo[];
  overall_suggestions: string;
  budget?: Budget;
}

export interface TripFormData {
  budget_limit?: number | null;
  city: string;
  start_date: string;
  end_date: string;
  travel_days: number;
  transportation: string;
  accommodation: string;
  preferences: string[];
  free_text_input: string;
}

export interface TripPlanResponse {
  success: boolean;
  message: string;
  data?: TripPlan;
}


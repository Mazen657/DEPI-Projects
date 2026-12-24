export interface Profile {
  user_id: number;
  name: string;
  email: string;
  age: number | null;
  height: number | null;
  gender: string | null;
  activity_level: string | null;
  onboarding_done: boolean;
}

export interface SignupInput {
  name: string;
  email: string;
  password: string;
  age?: number;
  height?: number;
  gender?: string;
}

export interface OnboardingInput {
  gender: "Male" | "Female";
  age: number;
  height: number;
  weight: number;
  activity_level: "sedentary" | "light" | "moderate" | "active";
  goal_type: "lose" | "maintain" | "gain";
  target_weight?: number;
}

export interface ProfileData {
  name: string;
  email: string;
  age: number | null;
  height: number | null;
  gender: string | null;
  activity_level: string | null;
  weight: number | null;
  goal: { daily_calories: number; target_weight: number; goal_type: string } | null;
  has_avatar: boolean;
  weeks_to_goal: number | null;
}

export interface Totals {
  calories: number;
  protein: number;
  carbs: number;
  fats: number;
}
export interface PlanItem {
  plan_item_id: number;
  food_id: number;
  food_name: string;
  name_ar: string | null;
  grams: number;
  calories: number;
  protein: number;
  carbs: number;
  fats: number;
}
export interface PlanMeal {
  plan_meal_id: number;
  meal_type: "breakfast" | "lunch" | "dinner" | "snack";
  title: string | null;
  items: PlanItem[];
  totals: Totals;
}
export interface PlanDay {
  day_index: number;
  meals: PlanMeal[];
  totals: Totals;
}
export interface DietPlan {
  plan_id: number;
  daily_calories: number;
  goal_type: string | null;
  notes: string | null;
  source: string | null;
  created_at: string;
  days: PlanDay[];
}
export const ALLERGEN_IDS = ["peanuts", "tree_nuts", "milk", "eggs", "gluten", "fish", "shellfish", "soy", "sesame"] as const;
export type AllergenId = (typeof ALLERGEN_IDS)[number];
export interface Allergies { allergens: AllergenId[]; other: string; answered?: boolean }

export interface FoodChip { food_id: number; food_name: string; name_ar: string | null }
/** What the app must ask before building a diet plan (GET /diet-plan/questions). */
export interface PlanQuestions {
  allergies_answered: boolean;
  allergies: { allergens: AllergenId[]; other: string };
  disliked_foods: FoodChip[]; disliked_other: string;
  liked_foods: FoodChip[]; liked_other: string;
}
/** The user's answers, sent with POST /diet-plan/generate. allergens is only sent when the allergy question was asked. */
export interface PlanAnswers {
  allergens?: AllergenId[]; allergies_other?: string;
  disliked_food_ids: number[]; disliked_other: string;
  liked_food_ids: number[]; liked_other: string;
}
export interface GenerateResult {
  plan: DietPlan;
  /** typed foods that were not found in the foods table */
  unmatched: string[];
  /** wanted foods that were left out (allergy or disliked) */
  skipped: string[];
}

export interface ChatReply {
  reply: string;
  references: { title: string; url?: string | null }[];
  /** what the assistant changed for the user: "water" | "sleep" | "weight" | "water_undo" */
  changed?: string[];
}

export interface MeasurementValues {
  waist_cm?: number; hips_cm?: number; chest_cm?: number; arm_cm?: number; thigh_cm?: number; calf_cm?: number;
}
export interface InbodyValues {
  body_fat_pct?: number; body_water_pct?: number; protein_pct?: number; bone_mass_kg?: number;
}
export type MeasurementEntry = { id: number; measured_on: string } & Record<keyof MeasurementValues, number | null>;
export type InbodyEntry = { id: number; measured_on: string } & Record<keyof InbodyValues, number | null>;

export interface Progress {
  weights: { day: string; weight: number }[];
  target_weight: number | null;
  measurements: MeasurementEntry[];
  inbody: InbodyEntry[];
}

export type ProfileInput = OnboardingInput & { name: string };

export type MealType = "breakfast" | "lunch" | "dinner" | "snack";

export interface Food {
  food_id: number;
  food_name: string;
  name_ar: string | null;
  calories_per_100g: number;
  protein_per_100g: number;
  carbs_per_100g: number;
  fats_per_100g: number;
}

export interface MealItem {
  item_id: number;
  food_name: string;
  name_ar: string | null;
  grams: number;
  calories: number;
  protein: number;
  carbs: number;
  fats: number;
}

export interface WeekDay {
  day: string;
  calories: number;
  water_ml: number;
  sleep_hours: number | null;
}

export interface Dashboard {
  day: string;
  goal: { daily_calories: number; target_weight: number; goal_type: string } | null;
  weight: number | null;
  water_goal_ml: number;
  sleep_goal_hours: number;
  totals: { calories: number; protein: number; carbs: number; fats: number };
  water_ml: number;
  sleep_hours: number | null;
  meals: Record<MealType, MealItem[]>;
  week: WeekDay[];
  weights: { day: string; weight: number }[];
}

interface AuthResponse {
  token: string;
}

export class ApiError extends Error {}

const KEY = "fitbite_token";
export const tokenStore = {
  get: () => localStorage.getItem(KEY),
  set: (t: string) => localStorage.setItem(KEY, t),
  clear: () => localStorage.removeItem(KEY),
};

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = tokenStore.get();
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: {
        ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    });
  } catch {
    throw new ApiError("Can’t reach the server. Is it running?");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 500)
      throw new ApiError("Server error. Check that PostgreSQL is running, then look at the terminal for details.");
    const d = (data as { detail?: unknown }).detail;
    if (typeof d === "string") throw new ApiError(d);
    if (Array.isArray(d) && d[0]?.msg) throw new ApiError(`${String(d[0].loc?.at(-1) ?? "Field")}: ${d[0].msg}`);
    throw new ApiError("Please check the fields and try again.");
  }
  return data as T;
}

const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });

export interface PhotoCandidate { label: string; name_ar: string; name_en: string; confidence: number; foods: Food[]; extras: Food[] }
export interface PhotoResult { unsure: boolean; question: string; candidates: PhotoCandidate[] }

export const api = {
  foodPhoto: (file: File, lang: string) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<PhotoResult>(`/food-photo?lang=${lang}`, { method: "POST", body: fd });
  },
  photoAnswer: (message: string) =>
    request<{ grams: number | null; meal_type: MealType | null }>("/food-photo/answer", json("POST", { message })),
  signup: (b: SignupInput) => request<AuthResponse>("/auth/signup", json("POST", b)),
  login: (b: { email: string; password: string }) => request<AuthResponse>("/auth/login", json("POST", b)),
  me: () => request<Profile>("/auth/me"),
  onboarding: (b: OnboardingInput) => request<{ daily_calories: number }>("/onboarding", json("POST", b)),
  uploadInbody: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ report_id: number }>("/inbody", { method: "POST", body: fd });
  },
  profile: () => request<ProfileData>("/profile"),
  updateProfile: (b: ProfileInput) =>
    request<{ daily_calories: number; weeks_to_goal: number | null }>("/profile", json("PUT", b)),
  uploadAvatar: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ ok: true }>("/profile/avatar", { method: "POST", body: fd });
  },
  deleteAvatar: () => request<{ ok: true }>("/profile/avatar", { method: "DELETE" }),
  dietPlan: () => request<{ plan: DietPlan | null }>("/diet-plan"),
  planQuestions: () => request<PlanQuestions>("/diet-plan/questions"),
  generatePlan: (b?: PlanAnswers) =>
    request<GenerateResult>("/diet-plan/generate", b ? json("POST", b) : { method: "POST" }),
  logPlanMeal: (id: number, day: string) => request<{ added: number }>(`/diet-plan/meals/${id}/log`, json("POST", { day })),
  allergies: () => request<Allergies>("/allergies"),
  saveAllergies: (b: Allergies) => request<Allergies>("/allergies", json("PUT", b)),
  chat: (message: string, day: string) => request<ChatReply>("/chat", json("POST", { message, day })),
  addMeasurements: (b: MeasurementValues & { measured_on?: string }) => request<{ ok: true }>("/body/measurements", json("POST", b)),
  measurements: () => request<MeasurementEntry[]>("/body/measurements"),
  deleteMeasurement: (id: number) => request<{ ok: true }>(`/body/measurements/${id}`, { method: "DELETE" }),
  addInbodyEntry: (b: InbodyValues & { measured_on?: string }) => request<{ ok: true }>("/body/inbody", json("POST", b)),
  inbodyEntries: () => request<InbodyEntry[]>("/body/inbody"),
  deleteInbodyEntry: (id: number) => request<{ ok: true }>(`/body/inbody/${id}`, { method: "DELETE" }),
  logWeight: (weight: number, day: string) => request<{ ok: true }>("/weight", json("POST", { weight, day })),
  progress: () => request<Progress>("/progress"),
  dashboard: (day: string) => request<Dashboard>(`/dashboard?day=${day}`),
  foods: (q: string) => request<Food[]>(`/foods?q=${encodeURIComponent(q)}`),
  logFood: (b: { food_id: number; grams: number; meal_type: MealType; day: string }) =>
    request<{ item_id: number }>("/meals/items", json("POST", b)),
  deleteFood: (id: number) => request<{ ok: true }>(`/meals/items/${id}`, { method: "DELETE" }),
  addWater: (amount_ml: number, day: string) => request<{ ok: true }>("/water", json("POST", { amount_ml, day })),
  undoWater: (day: string) => request<{ ok: true }>(`/water/last?day=${day}`, { method: "DELETE" }),
  saveSleep: (hours: number, day: string) => request<{ ok: true }>("/sleep", json("PUT", { hours, day })),
};

// The photo endpoint needs the login token, so an <img src> can't call it directly: fetch it as a blob instead.
export async function fetchAvatar(): Promise<string | null> {
  try {
    const res = await fetch("/api/profile/avatar", { headers: { Authorization: `Bearer ${tokenStore.get()}` } });
    return res.ok ? URL.createObjectURL(await res.blob()) : null;
  } catch {
    return null;
  }
}
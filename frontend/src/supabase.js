import { createClient } from "@supabase/supabase-js";

// From the Supabase dashboard: Project settings > API (the project URL and the
// publishable/anon key, which is safe to ship in the browser).
const url = import.meta.env.VITE_SUPABASE_URL;
const key = import.meta.env.VITE_SUPABASE_ANON_KEY;

export const supabaseConfigured = Boolean(url && key);
export const supabase = supabaseConfigured ? createClient(url, key) : null;

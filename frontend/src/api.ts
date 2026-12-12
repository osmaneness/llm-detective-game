// Backend ile konuşan tek dosya. Bileşenler fetch'i doğrudan çağırmaz.
// Buradaki tipler backend/app/main.py içindeki Pydantic modellerinin aynısıdır.

export interface Message {
  role: "user" | "assistant";
  content: string;
}

export interface StoryInfo {
  id: string;
  title: string;
  setting: string; // zaman ve yer
  summary: string;
  tags: string[];
  accuse_hint: string; // suçlama formundaki yer tutucu
}

export interface Suspect {
  id: string;
  name: string;
  role: string;
}

export interface NotebookEntry {
  id: string;
  text: string;
  source: string;
}

export interface Verdict {
  accused_name: string;
  outcome: "tam" | "kazandin" | "yontem_yanlis" | "yanlis_kisi";
  title: string;
  summary: string;
  killer_ok: boolean;
  method_ok: boolean;
  motive_ok: boolean;
  epilogue: string;
  critical_found: number;
  critical_total: number;
  questions_asked: number;
}

export interface GameState {
  session_id: string;
  story: StoryInfo;
  suspects: Suspect[];
  scene_report: string;
  notebook: NotebookEntry[];
  messages: Record<string, Message[]>;
  verdict: Verdict | null; // suçlama yapıldıysa oyun bitmiştir
  remaining_questions: number; // bugün sorulabilecek soru sayısı
}

export interface ChatResult {
  reply: string;
  new_clues: NotebookEntry[];
  remaining_questions: number;
}

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

// Hata durumunu çağıran tarafın ayırt edebilmesi için HTTP kodunu da taşır.
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch {
    // fetch yalnızca ağ hatasında fırlatır (sunucu kapalı, CORS vb.).
    throw new ApiError("Sunucuya ulaşılamadı.", 0);
  }

  if (!response.ok) {
    // FastAPI hata mesajını { detail: "..." } biçiminde döndürür.
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : "Bir hata oluştu.";
    throw new ApiError(detail, response.status);
  }
  return response.json();
}

export function listStories(): Promise<StoryInfo[]> {
  return request("/api/stories");
}

export function createSession(storyId: string): Promise<GameState> {
  return request("/api/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ story_id: storyId }),
  });
}

export function getSession(sessionId: string): Promise<GameState> {
  return request(`/api/sessions/${sessionId}`);
}

export function accuse(sessionId: string, suspectId: string, reasoning: string): Promise<Verdict> {
  return request(`/api/sessions/${sessionId}/accuse`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ suspect_id: suspectId, reasoning }),
  });
}

export function sendChat(sessionId: string, suspectId: string, message: string): Promise<ChatResult> {
  return request(`/api/sessions/${sessionId}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ suspect_id: suspectId, message }),
  });
}

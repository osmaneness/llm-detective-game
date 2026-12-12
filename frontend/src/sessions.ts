// Her hikâyenin oyun kimliği tarayıcıda ayrı saklanır; böylece oyuncu iki hikâyeyi
// aynı anda yarım bırakıp ana menüden istediğine dönebilir.

const KEY = "llm-dedektif-oyunlar"; // { hikâye id'si: oyun id'si }
const OLD_KEY = "kosk-session"; // çoklu hikâyeden önceki tek oyunluk anahtar

function readAll(): Record<string, string> {
  try {
    const all = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    // Eski sürümden kalan oyun ilk hikâyeye aittir; kaybolmasın diye taşınır.
    const old = localStorage.getItem(OLD_KEY);
    if (old && !all["koskte-olum"]) all["koskte-olum"] = old;
    return all;
  } catch {
    return {};
  }
}

function writeAll(all: Record<string, string>) {
  localStorage.setItem(KEY, JSON.stringify(all));
  localStorage.removeItem(OLD_KEY);
}

export function savedSession(storyId: string): string | null {
  return readAll()[storyId] ?? null;
}

export function saveSession(storyId: string, sessionId: string) {
  writeAll({ ...readAll(), [storyId]: sessionId });
}

export function forgetSession(storyId: string) {
  const all = readAll();
  delete all[storyId];
  writeAll(all);
}

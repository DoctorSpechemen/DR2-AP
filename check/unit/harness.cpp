// Test harness: runs the plugin's Archipelago logic (Ap.inc) on Linux against a pretend game.
#include "../shim/windows.h"
#include "../shim/safetyhook.hpp"
#include <string>
#include <map>
#include <set>
#include <vector>
#include <sys/stat.h>
#include <ctime>
#include <cassert>
#include <clocale>
#include <unistd.h>

// ---- pretend Windows
static DWORD g_fake_tick = 100000;
DWORD GetTickCount() { return g_fake_tick; }
void YieldProcessor() {}
LONG InterlockedIncrement(volatile LONG* p) { return ++*p; }
LONG InterlockedExchange(volatile LONG* target, LONG value) { LONG old = *target; *target = value; return old; }
static std::string Narrow(const wchar_t* w) { std::string s; for (; *w; ++w) s += (*w == L'\\') ? '/' : static_cast<char>(*w); return s; }
int _wfopen_s(FILE** file, const wchar_t* path, const wchar_t* mode) { *file = fopen(Narrow(path).c_str(), Narrow(mode).c_str()); return *file ? 0 : 1; }
static int g_fail_outbox_opens;   // the next so many opens of the outbox fail, as when another program has it open
FILE* _wfsopen(const wchar_t* path, const wchar_t* mode, int) { if (g_fail_outbox_opens > 0 && Narrow(path).find("outbox") != std::string::npos) { --g_fail_outbox_opens; return nullptr; } return fopen(Narrow(path).c_str(), Narrow(mode).c_str()); }
HANDLE CreateFileW(LPCWSTR path, DWORD, DWORD, void*, DWORD, DWORD, HANDLE) { FILE* f = fopen(Narrow(path).c_str(), "rb"); return f ? f : INVALID_HANDLE_VALUE; }
BOOL ReadFile(HANDLE h, void* buffer, DWORD size, DWORD* read, void*) { *read = fread(buffer, 1, size, static_cast<FILE*>(h)); return TRUE; }
BOOL CloseHandle(HANDLE h) { fclose(static_cast<FILE*>(h)); return TRUE; }
BOOL MoveFileExW(LPCWSTR from, LPCWSTR to, DWORD) { return rename(Narrow(from).c_str(), Narrow(to).c_str()) == 0; }
BOOL CreateDirectoryW(LPCWSTR path, void*) { std::string p = Narrow(path); while (!p.empty() && p.back() == '/') p.pop_back(); return mkdir(p.c_str(), 0777) == 0; }
static bool g_file_fresh = true;
BOOL GetFileAttributesExW(LPCWSTR path, GET_FILEEX_INFO_LEVELS, void* out) {
    struct stat st; if (stat(Narrow(path).c_str(), &st) != 0) return FALSE;
    auto* data = static_cast<WIN32_FILE_ATTRIBUTE_DATA*>(out);
    unsigned long long t = g_file_fresh ? 1000000000ULL : 1000000000ULL - 60ULL * 10000000ULL;
    data->ftLastWriteTime.dwLowDateTime = static_cast<DWORD>(t & 0xFFFFFFFF); data->ftLastWriteTime.dwHighDateTime = static_cast<DWORD>(t >> 32); return TRUE;
}
void GetSystemTimeAsFileTime(FILETIME* ft) { unsigned long long t = 1000000000ULL; ft->dwLowDateTime = static_cast<DWORD>(t & 0xFFFFFFFF); ft->dwHighDateTime = static_cast<DWORD>(t >> 32); }
int MultiByteToWideChar(UINT, DWORD, const char* s, int, wchar_t* out, int size) { int n = 0; for (; s[n] && n < size - 1; ++n) out[n] = static_cast<unsigned char>(s[n]); out[n] = 0; return n + 1; }
long long _strtoi64(const char* s, char** e, int b) { return strtoll(s, e, b); }
int strncpy_s(char* buffer, size_t size, const char* source, size_t) { strncpy(buffer, source, size - 1); buffer[size - 1] = 0; return 0; }
void SafetyHookMid::reset() {}
namespace safetyhook { SafetyHookMid create_mid(void*, void (*)(SafetyHookContext&)) { return {}; } }

template <typename... A> int sprintf_s(char* buffer, size_t size, const char* format, A... args) { return snprintf(buffer, size, format, args...); }
// ---- pretend Core.cpp
static std::vector<std::string> g_log;
static void Log(const char* format, ...) { char b[1024]; va_list a; va_start(a, format); vsnprintf(b, sizeof b, format, a); va_end(a); g_log.push_back(b); printf("    log: %s\n", b); }
static std::map<uint32_t, uint32_t> g_memory;   // pretend game memory, 4 bytes at a time
static std::map<uint32_t, std::string> g_texts;  // pretend text in game memory
static uintptr_t g_exe_start = 0x400000, g_exe_end = 0xEE2000;
static uintptr_t* g_results; static size_t g_result_count; static uintptr_t g_result_storage[64]; static uintptr_t g_result_storage2[64];
static bool IsInExe(uintptr_t a) { return a >= g_exe_start && a < g_exe_end; }
static bool SafeRead32(uintptr_t a, uint32_t* v) { auto f = g_memory.find(static_cast<uint32_t>(a)); if (f == g_memory.end()) return false; *v = f->second; return true; }
static bool SafeWrite32(uintptr_t a, uint32_t v) { g_memory[static_cast<uint32_t>(a)] = v; return true; }
static size_t SafeCopy(uintptr_t a, unsigned char* buffer, size_t size) {
    for (auto& t : g_texts) {   // an address inside a text (used to look at the byte after a name)
        if (a > t.first && a <= t.first + t.second.size()) { size_t n = 0; for (; n < size; ++n) { size_t i = a - t.first + n; buffer[n] = i < t.second.size() ? t.second[i] : 0; } return n; }
    }
    auto f = g_texts.find(static_cast<uint32_t>(a));
    if (f != g_texts.end()) { size_t n = 0; for (; n < size; ++n) buffer[n] = n < f->second.size() ? f->second[n] : 0; return n; }
    size_t n = 0;
    for (; n + 4 <= size; n += 4) { auto m = g_memory.find(static_cast<uint32_t>(a + n)); if (m == g_memory.end()) break; memcpy(buffer + n, &m->second, 4); }
    return n;
}
static bool ReadTextAt(uintptr_t a, char* buffer, size_t size) { auto f = g_texts.find(static_cast<uint32_t>(a)); if (f == g_texts.end()) return false; snprintf(buffer, size, "%s", f->second.c_str()); return f->second.size() >= 4; }
static float BitsToFloat(uint32_t b) { float v; memcpy(&v, &b, 4); return v; }
static uint32_t FloatToBits(float v) { uint32_t b; memcpy(&b, &v, 4); return b; }
static void FindText(const char* name) { g_results = g_result_storage; g_result_count = 0; for (auto& t : g_texts) if (t.second == name && g_result_count < 64) g_results[g_result_count++] = t.first; }
static std::vector<uint32_t> g_fake_missions;   // addresses of pretend mission definitions
static uint32_t g_fake_clock;                   // address of a pretend game clock, or 0
static uint32_t g_fake_hud;                     // address of a pretend on-screen display, or 0
static size_t ScanAllInto(uint32_t wanted, uint32_t* found, size_t capacity) { size_t n = 0; if (wanted == 0x400000 + 0x83D688 && g_fake_clock != 0 && capacity != 0) found[n++] = g_fake_clock; return n; }
static void ScanAll(uint32_t low, uint32_t) { g_results = g_result_storage2; g_result_count = 0; if (low == 0x400000 + 0x88F0CC) for (uint32_t d : g_fake_missions) g_results[g_result_count++] = d; if (low == 0x400000 + 0x8AEC40 && g_fake_hud != 0) g_results[g_result_count++] = g_fake_hud; if (low == 0x400000 + 0x83D688 && g_fake_clock != 0) g_results[g_result_count++] = g_fake_clock; }
static std::wstring PathInGameDir(const wchar_t* name) { return std::wstring(L"/tmp/aptest/") + name; }
static std::vector<std::string> g_toasts;
enum { kToastNormal = 0, kToastDanger, kToastProgression, kToastCaseGate };
static void QueueToast(const wchar_t* title, const wchar_t* text, int style = kToastNormal) { std::string s = Narrow(title) + " | " + Narrow(text); if (style == kToastProgression) s += " [purple]"; if (style == kToastCaseGate) s += " [orange]"; g_toasts.push_back(s); printf("    TOAST: %s\n", s.c_str()); }
static const uintptr_t kStatsKills = 0x38, kChangeMoneyFunction = 0x442060, kAwardPPFunction = 0x445EC0;
static const uint32_t kStats = 0x1000000;
static bool g_main_thread_ok = true;
static uintptr_t g_stats_now = kStats;   // 0: the main menu, where the game has no player
static uintptr_t FindPlayerStats() { return g_stats_now; }
static std::vector<std::string> g_calls;
static void ApOnGameMessage(uint32_t kind, uint32_t caller, uint32_t message, const uint32_t* carried);
static bool CallOnMainThread(uintptr_t function, uint32_t ecx, uint32_t, const uint32_t* args, uint32_t count, uint32_t*) {
    if (!g_main_thread_ok) return false;
    char b[200]; int n = snprintf(b, sizeof b, "call 0x%08X ecx=0x%X", static_cast<unsigned>(function), ecx);
    for (uint32_t i = 0; i < count; ++i) n += snprintf(b + n, sizeof b - n, " %u", args[i]);
    g_calls.push_back(b); printf("    GAME CALL: %s\n", b);
    if (function == g_exe_start + 0x442CD0) { uint32_t carried[6] = { args[0], 0, 0, 0, 0, 0 }; ApOnGameMessage(0x13, 0, 0x2000000, carried); }  // the game announces the key item
    return true;
}

#include "../Ap.inc"

// ---- the test itself
static std::string ReadAll(const char* path) { FILE* f = fopen(path, "rb"); if (!f) return "<missing>"; std::string s; char b[4096]; size_t n; while ((n = fread(b, 1, sizeof b, f)) > 0) s.append(b, n); fclose(f); return s; }
static void WriteItems(const std::string& body) { FILE* f = fopen("/tmp/aptest/dr2_ap_items.txt", "wb"); fputs(body.c_str(), f); fclose(f); }
static void Tick(int times = 1) { for (int i = 0; i < times; ++i) { g_fake_tick += 600; ApTick(); } }
static void Text(const char* text) { static uint32_t at = 0x3000000; at += 0x100; g_texts[at + 8] = text; uint32_t c[6] = {}; ApOnGameMessage(0x15, 0, at, c); }
static void Survivor(const char* name, uint32_t status) { static uint32_t rec = 0x4000000; rec += 0x100; g_texts[rec + 0x18] = name; uint32_t c[6] = { rec, status, 0, 0, 0, 0 }; ApOnGameMessage(0x63, 0, 0, c); }
static uint32_t Mission(const char* name, uint32_t state = 0) {   // makes, or updates, a pretend mission
    static std::map<std::string, uint32_t> made; static uint32_t next = 0x9000000;
    if (!made.count(name)) { uint32_t d = next; next += 0x1000; made[name] = d; g_fake_missions.push_back(d);
        g_memory[d] = 0x400000 + 0x88F0CC; g_texts[d + 0x1C] = name; g_memory[d + 0x3C] = strlen(name); g_memory[d + 0x104] = d + 0x800;
        g_memory[d + 0x804] = 0; g_memory[d + 0x810] = 0; g_memory[d + 0x818] = 0; g_memory[d + 0x820] = 0x8200000; }
    g_memory[made[name] + 0x808] = state; return made[name]; }
static int g_failed;
#define EXPECT(cond) do { if (!(cond)) { printf("FAILED: %s (line %d)\n", #cond, __LINE__); ++g_failed; } } while (0)
static bool Outbox(const std::string& line) { std::string all = ReadAll(("/tmp/aptest/dr2_ap_seeds/" + g_ap_seed + "/dr2_ap_outbox.txt").c_str()); return ("\n" + all).find("\n" + line + "\r\n") != std::string::npos; }
static size_t Count(const std::vector<std::string>& v, const std::string& part) { size_t n = 0; for (auto& s : v) n += s.find(part) != std::string::npos; return n; }

int main() {
    if (system("rm -rf /tmp/aptest && mkdir -p /tmp/aptest") != 0) return 2;
    const uint32_t player = 0x5000000;
    g_memory[player] = static_cast<uint32_t>(g_exe_start + kPlayerVtableOffset);
    g_memory[kStats + kStatsKills] = 12; g_memory[kStats + kStatsHealth] = FloatToBits(500.0f); g_memory[kStats + kStatsLevel] = 3;
    // the mod's own mission, as the game would hold it: not running yet (main menu)
    const uint32_t bridge = 0x8000000, bridge_instance = 0x8100000;
    g_memory[bridge] = static_cast<uint32_t>(g_exe_start + kMissionDefinitionVtable); g_texts[bridge + 0x1C] = "AP_Bridge"; g_memory[bridge + 0x3C] = 9;
    g_memory[bridge + 0x104] = bridge_instance; g_memory[bridge_instance + 0x08] = 0; g_memory[bridge_instance + 0x20] = 0x8200000;
    g_memory[0x8200000 + 0x34] = player;   // the mission system knows the player
    // one part of the mod's mission: the phone call
    const uint32_t call_part = 0x8300000;
    g_memory[call_part] = 0x400000 + 0x482E90; g_texts[call_part + 0x1C] = "AP_OnCall"; g_memory[call_part + 0x3C] = 9;
    g_memory[call_part + 0x0C] = 0; g_memory[call_part + 0x10] = 0; g_memory[call_part + 0x14] = bridge; g_memory[bridge + 0x0C] = call_part;
    ApStart();

    printf("== no client: nothing happens\n");
    Text("81552 Activated"); Tick(3);
    EXPECT(!g_ap_active); EXPECT(g_calls.empty());

    printf("== client appears with two items, but the game is still in a menu\n");
    WriteItems("seed 123-AB c\noption kill_milestones 3\noption level_checks 4\noption zombrex_checks 2\noption psychopaths on\noption survivors on\ntally Cases|0|19\n1|$5,000|Bob\n2|Zombrex|\n");
    Tick(3);
    EXPECT(g_ap_active); EXPECT(g_ap_seed == "123-AB_c"); EXPECT(g_calls.empty()); EXPECT(!g_ap_in_play);

    printf("== Chuck takes a hit: the game is in play, items arrive\n");
    { uint32_t c[6] = { player, FloatToBits(500.0f), FloatToBits(400.0f), 0, 0, 0 }; ApOnGameMessage(0x1A, 0, 0, c); }
    Tick(2); EXPECT(g_calls.empty());                       // a hit alone is not enough: the save is still loading
    g_memory[bridge_instance + 0x08] = 1; Tick(3); EXPECT(g_calls.empty());   // live, but not yet for three seconds
    Tick(5);
    EXPECT(g_ap_in_play); EXPECT(Count(g_calls, "0x00842060 ecx=0x1000000 5000 0 0") == 1); EXPECT(Count(g_calls, "0x00842CD0 ecx=0x1000000 85001 0") == 1);
    EXPECT(Count(g_toasts, "Item received | $5,000 from Bob") == 1); EXPECT(Count(g_toasts, "Item received | Zombrex") == 1);
    EXPECT(ApStateGet("ap_index") == 2); EXPECT(ApStateGet("zombrex_found") == 0);   // our own Zombrex is not a find
    Tick(3); EXPECT(g_calls.size() == 2);                                             // and nothing is handed out twice

    printf("== cases and psychopaths come from mission states\n");
    Mission("Case1-3", 1); Mission("Case1-4", 0); Mission("TIRUltimateFan1", 1); Mission("Case7-3", 0); Mission("TheFacts", 0); Mission("Overtime", 0);
    g_ap_watched_missions.clear(); Tick(2);
    Text("81553 Completed"); Text("81554 Activated"); Tick(); EXPECT(!Outbox("Case 1-3: Insecurity"));   // messages alone no longer count
    Mission("Case1-3", 2); Tick(2); EXPECT(Outbox("Case 1-3: Insecurity"));
    Mission("Case1-4", 1); Tick(2); EXPECT(!Outbox("Case 1-4: Alliance"));
    Mission("Case1-4", 3); Tick(2); EXPECT(!Outbox("Case 1-4: Alliance")); EXPECT(Count(g_toasts, "Case 1-4: Alliance was failed") == 1);
    Mission("Case1-4", 2); Tick(2); EXPECT(Outbox("Case 1-4: Alliance"));
    printf("== survivors, psychopaths, level, Zombrex found, kills\n");
    Survivor("srv_esther", 0); Tick(); EXPECT(!Outbox("Rescue Esther Alwin"));
    Survivor("srv_esther", 2); Survivor("srv_jack_0", 2); Survivor("srv_nobody", 2); Tick();
    EXPECT(Outbox("Rescue Esther Alwin")); EXPECT(Outbox("Rescue Jack Ellis"));
    Text("80001 Completed"); Tick(); EXPECT(!Outbox("Psychopath: Meet the Contestants"));
    Mission("TIRUltimateFan1", 2); Tick(2); EXPECT(Outbox("Psychopath: Meet the Contestants"));
    { uint32_t c[6] = { 3102, 0, 9, 0, 1, 1 }; ApOnGameMessage(0x62, 0, 0, c); } Tick();
    // the level-up notice's number (9 here) is not the level: only the stats block's own number, 3, counts
    EXPECT(Outbox("Reach Level 3")); EXPECT(!Outbox("Reach Level 4"));
    g_memory[kStats + 0x20] = 9; Tick();
    EXPECT(Outbox("Reach Level 2")); EXPECT(Outbox("Reach Level 5")); EXPECT(!Outbox("Reach Level 6"));   // option: 4 level checks
    { uint32_t c[6] = { 85001, 0, 0, 0, 0, 0 }; ApOnGameMessage(0x13, 0, 0, c); ApOnGameMessage(0x13, 0, 0, c); ApOnGameMessage(0x13, 0, 0, c); } Tick();
    EXPECT(Outbox("Zombrex Found 1")); EXPECT(Outbox("Zombrex Found 2")); EXPECT(!Outbox("Zombrex Found 3"));
    g_memory[kStats + kStatsKills] = 260; Tick();
    EXPECT(Outbox("Kill 50 Zombies")); EXPECT(Outbox("Kill 200 Zombies")); EXPECT(!Outbox("Kill 400 Zombies"));

    printf("== death goes out once; a DeathLink coming in kills and is not echoed\n");
    { uint32_t c[6] = { player, FloatToBits(1.0f), FloatToBits(0.0f), 0, 0, 0 }; ApOnGameMessage(0x1A, 0, 0, c); ApOnGameMessage(0x06, static_cast<uint32_t>(g_exe_start + kDeathMessageCallerOffset), 0, c); } Tick();
    EXPECT(ReadAll("/tmp/aptest/dr2_ap_deaths.txt") == "died\r\n");
    remove("/tmp/aptest/dr2_ap_deaths.txt"); g_fake_tick += 60000;
    EXPECT(ApHandleCommand("deathlink Bob fell in a pit.")); Tick();
    EXPECT(BitsToFloat(g_memory[kStats + kStatsHealth]) == 0.0f); EXPECT(Count(g_toasts, "DeathLink | Bob fell in a pit.") == 1);
    g_fake_tick += 300000;   // Chuck only dies at his next hit or landing: five minutes later here
    { uint32_t c[6] = { player, FloatToBits(1.0f), FloatToBits(0.0f), 0, 0, 0 }; ApOnGameMessage(0x1A, 0, 0, c); } Tick();
    EXPECT(ReadAll("/tmp/aptest/dr2_ap_deaths.txt") == "<missing>");
    g_fake_tick += 60000;    // a later death of his own does go out
    { uint32_t c[6] = { player, FloatToBits(1.0f), FloatToBits(0.0f), 0, 0, 0 }; ApOnGameMessage(0x1A, 0, 0, c); } Tick();
    EXPECT(ReadAll("/tmp/aptest/dr2_ap_deaths.txt") == "died\r\n");

    printf("== traps that cannot run yet are owed and run later; a busy game delays items\n");
    WriteItems("seed 123-AB c\n1|$5,000|Bob\n2|Zombrex|\n3|Naked Trap|Bob\n4|Wrong Number Trap|\n5|1,000 PP|\n6|Case 2 Missions|Ann\n7|Mystery Item|\n");
    g_main_thread_ok = false; Tick(); EXPECT(ApStateGet("ap_index") == 4);          // traps pass, PP waits for the game
    EXPECT(ApStateGet("naked_owed") == 1); EXPECT(ApStateGet(ApOwedKey(kApTrapWrongNumber)) == 1);   // neither trap is lost
    g_main_thread_ok = true; Tick();
    EXPECT(ApStateGet("ap_index") == 7); EXPECT(Count(g_calls, "0x00845EC0 ecx=0x1000000 1000 3104 1 0") == 1); EXPECT(ApStateGet("gate_2") == 1);
    // the outfit's definition appears (its name sits at +0x18): the owed traps run at the next retry
    const uint32_t def = 0x6000000; g_memory[def] = 0x00C8D870; g_texts[def + 0x18] = "NakedOutfitDispenser";
    g_fake_tick += 11000; Tick(2);
    EXPECT(Count(g_calls, "0x00636DA0 ecx=0x0 83886080 100663296 1") == 1); EXPECT(ApStateGet("naked_owed") == 0);
    EXPECT(Count(g_calls, "0x007071F0 ecx=0x8300000") == 1); EXPECT(ApStateGet(ApOwedKey(kApTrapWrongNumber)) == 0);

    printf("== regive after loading an older save: no traps, no gates\n");
    size_t before = g_calls.size(); EXPECT(ApHandleCommand("regive 6")); Tick();
    EXPECT(g_calls.size() == before + 2);   // Zombrex and 1,000 PP; not the trap, the gate or the unknown item
    EXPECT(ApStateGet("zombrex_found") == 3);

    printf("== The Facts and Overtime\n");
    Mission("Case7-3", 2); Tick(2); EXPECT(Outbox("Case 7-3: What Lies Beneath")); EXPECT(!Outbox("GOAL: The Facts"));
    Mission("TheFacts", 1); Tick(2); EXPECT(!Outbox("GOAL: The Facts"));
    Mission("TheFacts", 2); Tick(2); EXPECT(Outbox("GOAL: The Facts")); EXPECT(Outbox("The Facts")); EXPECT(!Outbox("GOAL: Overtime"));
    Mission("Overtime", 2); Tick(2); EXPECT(Outbox("GOAL: Overtime"));
    printf("== client closes; a new session picks the multiworld up where it left off\n");
    g_file_fresh = false; Tick(); EXPECT(!g_ap_active);
    Survivor("srv_chad", 2); Tick(); EXPECT(!Outbox("Rescue Chad Elchart"));
    g_ap_seed.clear(); g_ap_sent.clear(); g_ap_state.clear(); g_file_fresh = true; before = g_calls.size(); Tick(2);
    EXPECT(g_ap_active); EXPECT(ApStateGet("ap_index") == 7); EXPECT(g_calls.size() == before); EXPECT(g_ap_sent.count("Rescue Esther Alwin") == 1);
    EXPECT(ApHandleCommand("sendcheck Rescue Chad Elchart")); EXPECT(Outbox("Rescue Chad Elchart"));
    EXPECT(!ApHandleCommand("scan 5")); EXPECT(ApHandleCommand("ap"));
    printf("== bonus notices: Katey's gifts and sprayed Zombrex posters are counted\n");
    g_ap_option_sprays = 2; g_ap_option_gifts = true;
    { uint32_t c[6] = { 3145, 15000, 3, 0, 0, 15000 }; ApOnGameMessage(0x5F, 0, 0, c); } Tick();
    { uint32_t c[6] = { 2911, 1000, 3, 0, 0, 1000 }; ApOnGameMessage(0x5F, 0, 0, c); ApOnGameMessage(0x5F, 0, 0, c); ApOnGameMessage(0x5F, 0, 0, c); } Tick();
    { uint32_t c[6] = { 2909, 1000, 3, 0, 0, 1000 }; ApOnGameMessage(0x5F, 0, 0, c); } Tick();   // another bonus: ignored
    EXPECT(Outbox("Katey's Gift 1")); EXPECT(Outbox("Zombrex Poster Sprayed 1")); EXPECT(Outbox("Zombrex Poster Sprayed 2"));
    EXPECT(!Outbox("Zombrex Poster Sprayed 3"));   // the option asked for two
    EXPECT(ApStateGet("gifts_given") == 1); EXPECT(ApStateGet("posters_sprayed") == 3);
    // a poster sprayed again after loading a save counts nothing; a different one counts
    EXPECT(ApNoteSpray(5)); EXPECT(ApStateGet("posters_sprayed") == 4);
    EXPECT(!ApNoteSpray(5)); EXPECT(ApStateGet("posters_sprayed") == 4);
    EXPECT(ApNoteSpray(6)); EXPECT(ApStateGet("posters_sprayed") == 5);
    g_ap_state.erase("spray_5"); g_ap_state.erase("spray_6"); ApStateSet("posters_sprayed", 3);
    // which poster: the nearest within reach of where Chuck stands, whatever the level
    { const int n = static_cast<int>(sizeof(kApSprayPosters) / sizeof(kApSprayPosters[0])); EXPECT(n == 35);
      for (int i = 0; i < n; ++i) EXPECT(ApNearestSprayPoster(kApSprayPosters[i].x + 3.0f, kApSprayPosters[i].y, kApSprayPosters[i].z - 4.0f) == i);
      EXPECT(ApNearestSprayPoster(9000.0f, 0.0f, 9000.0f) == -1);
      { const std::string pad(24, '\0'), d = "data/datafile/shader_settings/";
        EXPECT(ApLevelFromNames(pad + d + "safehouse.csv" + pad + d + "safehouse_medical.csv" + pad + d + "safehouse_security.csv") == "safehouse");
        EXPECT(ApLevelFromNames(pad + d + "royal_flush_mall.csv" + pad + d + "royal_flush_roysmart.csv" + pad + d + "royal_flush_stores.csv"
                                + pad + d + "safehouse.csv" + pad + "casino.csv") == "royal_flush");
        // A load that still holds the plaza's names next to the safe house's: the safe house wins.
        EXPECT(ApLevelFromNames(pad + d + "royal_flush_mall.csv" + pad + d + "royal_flush_roysmart.csv" + pad + d + "royal_flush_stores.csv"
                                + pad + d + "safehouse.csv" + pad + d + "safehouse_medical.csv" + pad + d + "safehouse_basement.csv") == "safehouse");
        EXPECT(ApLevelFromNames(pad + "nob_safehouse_white" + pad) == ""); EXPECT(ApLevelFromNames("") == "");
        EXPECT(!ApInSafeHouse()); }
      { const int n = static_cast<int>(sizeof(kApGiftBoxes) / sizeof(kApGiftBoxes[0])); EXPECT(n == 20);
        for (int i = 0; i < n; ++i) { const long long p = kApGiftBoxes[i].price; EXPECT(p >= 24000 && p <= 447000);
          EXPECT(ApBoxForPrice(p) == i && ApBoxForPrice(p * 9 / 10) == i && ApBoxForPrice(p * 8 / 10) == i && ApBoxForPrice(p * 81 / 100) == i); }
        EXPECT(ApBoxForPrice(25000) == -1 && ApBoxForPrice(3000) == -1 && ApBoxForPrice(0) == -1);
        // The seed's prices from the client (Gift Basket Price 25%), then back to normal for the tests below.
        ApSetBoxPrices("1,2,3"); EXPECT(!g_ap_box_prices_set);                      // the wrong count: ignored
        ApSetBoxPrices("6000,32000,68200,11800,48200,6500,29500,37500,46800,91200,16800,71200,111800,65200,50500,22200,30200,72800,32200,18000"); EXPECT(g_ap_box_prices_set);
        EXPECT(ApBoxForPrice(6000) == 0 && ApBoxForPrice(48200) == 4 && ApBoxForPrice(48200 * 9 / 10) == 4);
        EXPECT(ApBoxForPrice(kApGiftBoxes[4].price) == -1);                         // the normal price no longer counts
        ApSetBoxPrices("6000,32000,68200,11800,48200,6500,29500,37500,46800,91200,16800,71200,111800,65200,50500,22200,30200,72800,32200,18000,5"); EXPECT(ApBoxPrice(0) == 6000);                   // too many: ignored, kept as they were
        g_ap_box_prices_set = false; EXPECT(ApBoxForPrice(kApGiftBoxes[4].price) == 4);
        EXPECT(ApNearPawnshop(-205.09f, -4.24f, 38.52f, 40.0f) && !ApNearPawnshop(0.0f, 0.0f, 0.0f, 40.0f));
        g_ap_option_boxes = 20;
        g_ap_money_paid = kApGiftBoxes[3].price; g_ap_money_paid_in_shop = false; ApJudgePayment();
        EXPECT(ApStateGet("box_3") == 0 && g_ap_money_paid == 0);                 // paid elsewhere: not a box
        g_ap_money_paid = kApGiftBoxes[3].price * 9 / 10; g_ap_money_paid_in_shop = true; ApJudgePayment();
        EXPECT(ApStateGet("box_3") == 1);                                         // bought, with 10% off
        g_ap_money_paid = 12345; g_ap_money_paid_in_shop = true; ApJudgePayment();
        EXPECT(ApStateGet("box_3") == 1 && ApStateGet("box_0") == 0); }
      { // progressive gates: each copy opens the lowest case still closed, whichever copy it is
        for (int n = 2; n <= kApLastCase; ++n) ApStateSet("gate_" + std::to_string(n), 0);
        ApStateSet("gate_2", 1);                                   // Case 2 already open (e.g. a named item)
        const ApItem* gate = ApFindItem("Progressive Case Gate");
        EXPECT(gate != nullptr && gate->kind == kApItemCaseGate && gate->value == 0);
        EXPECT(ApApplyItem(*gate, 0));
        EXPECT(ApStateGet("gate_3") == 1 && ApStateGet("gate_4") == 0);
        EXPECT(ApItemMessage(gate, gate->name, "Ann") == "Case 3 Missions from Ann");
        for (int i = 0; i < 4; ++i) EXPECT(ApApplyItem(*gate, 0));
        EXPECT(ApStateGet("gate_7") == 1);
        EXPECT(ApApplyItem(*gate, 0));                             // a spare copy does no harm
        EXPECT(ApItemMessage(gate, gate->name, "").find("every case is open") != std::string::npos);
        for (int n = 2; n <= kApLastCase; ++n) ApStateSet("gate_" + std::to_string(n), 0); }
      { // collectible gates (1.1): known items, purple box, nothing to hand over
        const ApItem* paper = ApFindItem("Katey's Gift Gate");
        const ApItem* pass = ApFindItem("Movie Poster Gate");
        const ApItem* permit = ApFindItem("Zombrex Poster Gate");
        EXPECT(paper && pass && permit && paper->kind == kApItemUnlock && paper->progression == 1);
        EXPECT(paper && ApApplyItem(*paper, 0));
        EXPECT(paper && ApItemMessage(paper, paper->name, "Ann") == "Katey's Gift Gate from Ann");
        EXPECT(permit && ApItemMessage(permit, permit->name, "") == "Zombrex Poster Gate"); }
      { // which collectible gates the seed has, and which have arrived
        ApSetCollectibleGates("gift,poster");
        EXPECT(g_ap_gated[1] && g_ap_gated[2] && !g_ap_gated[3]);
        ApSetCollectibleGates("-");
        EXPECT(!g_ap_gated[1] && !g_ap_gated[2] && !g_ap_gated[3]);
        std::vector<ApReceivedItem> got = { { 0, "Movie Poster Gate", "Ann" }, { 1, "Zombrex", "Bo" } };
        ApNoteGates(got);
        EXPECT(!g_ap_gate_in[1] && g_ap_gate_in[2] && !g_ap_gate_in[3]);
        ApNoteGates({});
        EXPECT(!g_ap_gate_in[2]); }
      { // area keys: which arrived, what each case still waits for, how the areas join
        g_ap_option_area_keys = true;
        ApNoteGates({});
        EXPECT(ApOpenAreas(0) == ((1u << 8) | (1u << 7)));            // the safe house and Royal Flush only
        // only ways that are open from the start: the Arena and South Plaza are reached from the street, South Plaza
        // only with all three of Case 1's keys, and nothing is reached through the Underground
        EXPECT((ApOpenAreas(1u << 2) & (1u << 0)) && !(ApOpenAreas(1u << 2) & (1u << 1)));                 // Americana key: no Arena
        EXPECT((ApOpenAreas(1u << 0) & (1u << 5)) && (ApOpenAreas(1u << 0) & (1u << 1)));                  // street key: streets and Arena
        EXPECT(!(ApOpenAreas((1u << 0) | (1u << 1)) & (1u << 9)));                                        // streets + South Plaza keys: not yet
        EXPECT(ApOpenAreas((1u << 0) | (1u << 1) | (1u << 2)) & (1u << 9));                               // with Americana's too
        EXPECT((ApOpenAreas((1u << 7) | (1u << 5)) & (1u << 10)) && !(ApOpenAreas((1u << 7) | (1u << 5)) & (1u << 11)));   // Underground + Yucatan keys
        EXPECT(ApCaseKeyWanted(1) == "South Plaza Key" || ApCaseKeyWanted(1) == "Americana Casino Key");
        std::vector<ApReceivedItem> got = { { 0, "Americana Casino Key", "Ann" } };
        ApNoteGates(got);
        EXPECT(g_ap_keys_in == 0x04);
        EXPECT(ApCaseKeyWanted(1) == "Fortune City Key" || ApCaseKeyWanted(1) == "South Plaza Key");   // the Arena comes with Americana
        got.push_back({ 1, "South Plaza Key", "Bo" });
        ApNoteGates(got);
        EXPECT(ApCaseKeyWanted(1) == "Fortune City Key");              // Case 1-2 reaches South Plaza from the street
        { auto all = got; all.push_back({ 9, "Fortune City Key", "Ed" }); ApNoteGates(all);
          EXPECT(ApCaseKeyWanted(1).empty()); ApNoteGates(got); }
        EXPECT(ApCaseKeyWanted(4) == "Yucatan Casino Key");
        got.push_back({ 2, "Yucatan Casino Key", "Cy" });
        ApNoteGates(got);
        EXPECT(ApCaseKeyWanted(4) == "a key that opens the way");     // no street, Slot Ranch or Underground key
        got.push_back({ 3, "Slot Ranch Key", "Di" });
        ApNoteGates(got);
        EXPECT(ApCaseKeyWanted(4).empty());                            // Royal Flush -> Slot Ranch -> Yucatan
        EXPECT(ApCaseKeyWanted(5) == "Fortune City Key");
        g_ap_option_area_keys = false;
        EXPECT(ApCaseKeyWanted(7).empty());
        ApNoteGates({}); }
      { // teleport and heavy boots: the client's request is kept for the next tick; with no game to run the
        // bridge's "AP_JumpOff", the trap is not delivered (it is tried again later) and no timer is started
        EXPECT(ApHandleCommand("warp 9"));
        EXPECT(g_ap_warp_wanted == 9);
        InterlockedExchange(&g_ap_warp_wanted, -1);
        EXPECT(std::string(kApWarpNames[9]) == "Yucatan Casino");
        EXPECT(!ApHeavyBootsTrap());
        EXPECT(g_ap_heavy_boots_until == 0);
        bool owed = false;   // a Heavy Boots that could not run is tried again like the other traps
        for (const int trap : kApOwedTraps) owed = owed || trap == kApTrapHeavyBoots;
        EXPECT(owed); }
      { // the prologue: no door is locked and nobody teleports until Chuck has reached the safe house once
        const std::string seed = g_ap_seed; if (g_ap_seed.empty()) g_ap_seed = "prologue-test";
        g_ap_state.erase("reached_safehouse");
        g_ap_level = "arena"; g_ap_level_read_at = GetTickCount();
        EXPECT(!ApPrologueOver());
        g_ap_warp_asked_at = GetTickCount(); InterlockedExchange(&g_ap_warp_wanted, 2);
        ApDoWarp(); EXPECT(g_ap_warp_wanted == -1);                       // refused, and the request is gone
        g_ap_level = "safehouse"; g_ap_level_read_at = GetTickCount();
        EXPECT(ApPrologueOver());
        g_ap_level = "arena"; g_ap_level_read_at = GetTickCount();
        EXPECT(ApPrologueOver());                                           // remembered from now on
        g_ap_warp_asked_at = GetTickCount() - 60000; InterlockedExchange(&g_ap_warp_wanted, 2);
        ApDoWarp(); EXPECT(g_ap_warp_wanted == -1);                       // asked a minute ago: dropped
        // only from ordinary areas, by their exact names: never a rooftop, the TIR stage or a boss fight
        for (const char* place : { "yucatan_roof", "fortune_exterior", "arena_stadium", "arena_battle", "tape_die", "laboratory", "" }) {
            g_ap_level = place; g_ap_level_read_at = GetTickCount(); g_toasts.clear();
            g_ap_warp_asked_at = GetTickCount(); InterlockedExchange(&g_ap_warp_wanted, 2);
            ApDoWarp(); EXPECT(g_ap_warp_wanted == -1); EXPECT(!g_toasts.empty() && g_toasts.back().find("can't teleport") != std::string::npos); }
        for (const char* place : { "arena", "slot_ranch", "fortune", "south_plaza", "royal_flush", "safehouse" }) {
            g_ap_level = place; g_ap_level_read_at = GetTickCount(); g_toasts.clear();
            g_ap_warp_asked_at = GetTickCount(); InterlockedExchange(&g_ap_warp_wanted, 2);
            ApDoWarp(); EXPECT(g_toasts.empty() || g_toasts.back().find("can't teleport") == std::string::npos); }
        g_ap_level = ""; g_ap_level_read_at = 0; g_ap_state.erase("reached_safehouse"); g_ap_seed = seed; }
      EXPECT(ApIsPawnshopSpot(-205.09f, -4.24f, 38.52f));        // where Chuck stood after buying one
      EXPECT(!ApIsPawnshopSpot(-107.290f, -0.542f, -107.391f));  // the free Zombrex nearest to a shop
      EXPECT(!ApIsPawnshopSpot(25.332f, -5.205f, 17.774f)); EXPECT(!ApIsPawnshopSpot(294.764f, 6.026f, -294.288f));
      EXPECT(!ApIsPawnshopSpot(-314.565f, 0.367f, -76.620f)); EXPECT(!ApIsPawnshopSpot(-58.290f, 1.796f, -142.153f));
      EXPECT(ApNearestSprayPoster(kApSprayPosters[0].x + 13.0f, kApSprayPosters[0].y, kApSprayPosters[0].z) != 0); }
    printf("== upgrade items and the clock option\n");
    const uint32_t rate = 0x400000 + 0x950D00;
    g_memory[rate] = 12; g_memory[kStats + 0x5C] = 4; g_memory[kStats + 0x60] = 11;
    g_memory[kStats + 0x54] = 1; g_memory[kStats + 0x58] = 0; g_memory[kStats + 0x64] = 1;
    g_fake_hud = 0x5000000; g_memory[g_fake_hud] = 0x400000 + 0x8AEC40; g_memory[g_fake_hud + 0x1C] = kStats; g_memory[g_fake_hud + 0x1D8] = 4;
    g_memory[kStats + 0x2C] = FloatToBits(250.0f);
    WriteItems("seed 123-AB c\noption timer_mode slowed\n1|$5,000|Bob\n2|Zombrex|\n3|Naked Trap|Bob\n4|Wrong Number Trap|\n5|1,000 PP|\n6|Case 2 Missions|Ann\n7|Mystery Item|\n"
               "8|Health Upgrade|Ann\n9|Inventory Slot|\n10|Inventory Slot|\n");
    Tick(2);
    EXPECT(g_memory[kStats + 0x5C] == 5);     // one more health block
    EXPECT(BitsToFloat(g_memory[kStats + 0x2C]) == 500.0f);   // and health is filled right up, as in the unmodified game
    EXPECT(Count(g_calls, "call 0x007F1E80 ecx=0x5000000") == 1);   // and the health bar is told to redraw, once
    EXPECT(g_memory[kStats + 0x60] == 12);    // 11 -> 12, and the second one stops at the game's limit
    EXPECT(ApStateGet("ap_index") == 10);
    EXPECT(Count(g_toasts, "Case 2 Missions from Ann [purple]") == 0);   // case gates are orange, never purple
    EXPECT(Count(g_toasts, "Item received | Health Upgrade from Ann") == 1);   // upgrades are "useful" since 2026-11-24: the plain box
    EXPECT(Count(g_toasts, "Item received | Inventory Slot") == 2); EXPECT(Count(g_toasts, "$5,000 from Bob [purple]") == 0);
    EXPECT(g_memory[rate] == 6);              // slowed: half speed
    g_memory[rate] = 99; g_ap_option_clock_rate = 12; ApSetClockRate(12); EXPECT(g_memory[rate] == 99);   // an unknown value is left alone
    g_memory[rate] = 6; ApStop(); EXPECT(g_memory[rate] == 12);   // and the normal clock comes back when the plugin stops
    printf("== live file for the tracker page\n");
    g_ap_option_level_stats = true;   // stats are the game's own here; holding them is tested below
    g_file_fresh = true; g_ap_seed.clear(); Tick(2);
    g_memory[kStats + 0x54] = 3; g_memory[kStats + 0x58] = 0; g_memory[kStats + 0x5C] = 7; g_memory[kStats + 0x60] = 6; g_memory[kStats + 0x64] = 2;
    remove("/tmp/aptest/dr2_ap_live.txt"); g_fake_tick += 3000; Tick();
    { const std::string live = ReadAll("/tmp/aptest/dr2_ap_live.txt");
      EXPECT(live.find("health 7\r\nslots 6\r\nattack 3\r\nspeed 0\r\nthrow 2\r\n") == 0);
      EXPECT(live.find("posters_open ") != std::string::npos || ApMissionState("Case1-1") < 0); }
    g_memory[kStats + 0x54] = 99; remove("/tmp/aptest/dr2_ap_live.txt"); g_fake_tick += 3000; Tick();
    EXPECT(ReadAll("/tmp/aptest/dr2_ap_live.txt") == "<missing>");   // a stat out of range: the block is not ready, nothing written
    g_memory[kStats + 0x54] = 3;
    printf("== stats held when levelling up should not raise them\n");
    g_ap_option_level_stats = false; g_calls.clear();
    g_memory[kStats + 0x5C] = 4; g_memory[kStats + 0x60] = 4; g_memory[kStats + 0x54] = 1; g_memory[kStats + 0x58] = 0; g_memory[kStats + 0x64] = 1;
    g_memory[kStats + 0x2C] = FloatToBits(400.0f);
    WriteItems("seed holdtest\n"); Tick(2);
    EXPECT(ApStateGet("stats_noted") == 1); EXPECT(ApStateGet("base_5C") == 4); EXPECT(ApStateGet("base_58") == 0);
    // a level-up raises health, slots and attack: all three are put back, and the bar is redrawn once
    g_memory[kStats + 0x5C] = 5; g_memory[kStats + 0x60] = 5; g_memory[kStats + 0x54] = 2; g_memory[kStats + 0x2C] = FloatToBits(500.0f);
    Tick();
    EXPECT(g_memory[kStats + 0x5C] == 4); EXPECT(g_memory[kStats + 0x60] == 4); EXPECT(g_memory[kStats + 0x54] == 1);
    EXPECT(BitsToFloat(g_memory[kStats + 0x2C]) == 400.0f);   // health brought down to fit four blocks
    EXPECT(Count(g_calls, "call 0x007F1E80") == 1);
    // upgrade items raise them, one each; speed goes from 0, and a third Speed Upgrade past the limit of 3 changes nothing
    WriteItems("seed holdtest\n1|Attack Upgrade|Ann\n2|Speed Upgrade|Ann\n3|Throw Upgrade|Ann\n"); Tick(2);
    EXPECT(g_memory[kStats + 0x54] == 2); EXPECT(g_memory[kStats + 0x58] == 1); EXPECT(g_memory[kStats + 0x64] == 2);
    WriteItems("seed holdtest\n1|Attack Upgrade|Ann\n2|Speed Upgrade|Ann\n3|Throw Upgrade|Ann\n4|Speed Upgrade|\n5|Speed Upgrade|\n6|Speed Upgrade|\n"); Tick(2);
    EXPECT(g_memory[kStats + 0x58] == 3); EXPECT(ApStateGet("up_58") == 4);
    // loading an older save (stats back to the start) gives the upgrades back
    g_memory[kStats + 0x54] = 1; g_memory[kStats + 0x58] = 0; g_memory[kStats + 0x64] = 1; Tick();
    EXPECT(g_memory[kStats + 0x54] == 2); EXPECT(g_memory[kStats + 0x58] == 3); EXPECT(g_memory[kStats + 0x64] == 2);
    // a Health Upgrade: one more block, health filled right up, bar redrawn
    g_calls.clear();
    WriteItems("seed holdtest\n1|Attack Upgrade|Ann\n2|Speed Upgrade|Ann\n3|Throw Upgrade|Ann\n4|Speed Upgrade|\n5|Speed Upgrade|\n6|Speed Upgrade|\n7|Health Upgrade|Ann\n"); Tick(2);
    EXPECT(g_memory[kStats + 0x5C] == 5); EXPECT(BitsToFloat(g_memory[kStats + 0x2C]) == 500.0f); EXPECT(Count(g_calls, "call 0x007F1E80") == 1);
    // "regive" must not count held upgrades a second time
    { const long long before = ApStateGet("up_54"); EXPECT(ApHandleCommand("regive 7")); Tick(2); EXPECT(ApStateGet("up_54") == before); EXPECT(g_memory[kStats + 0x54] == 2); }
    // with the option on, the game's own level-ups stand
    g_ap_option_level_stats = true; g_memory[kStats + 0x54] = 5; Tick(); EXPECT(g_memory[kStats + 0x54] == 5);
    g_ap_option_level_stats = false;

    printf("== case gates hold the clock\n");
    {
        const uint32_t speed = 0x400000 + 0x950D00;
        auto set_clock = [](uint32_t d, uint32_t h, uint32_t m) { g_memory[g_fake_clock + 0x14] = d; g_memory[g_fake_clock + 0x18] = h; g_memory[g_fake_clock + 0x1C] = m; g_memory[g_fake_clock + 0x20] = 0; };
        g_fake_clock = 0x6000000; g_memory[g_fake_clock] = 0x400000 + 0x83D688; set_clock(0, 12, 0);
        g_memory[speed] = 12; g_toasts.clear(); g_ap_option_clock_rate = 12;
        WriteItems("seed gatetest\noption case_gates on\n"); g_fake_tick += 6000; Tick(2);
        EXPECT(g_memory[speed] == 12);                       // midday on day 1: nothing to hold for
        set_clock(0, 19, 27); Tick();                         // 19:27, three minutes before Case 2: still running
        EXPECT(g_memory[speed] == 12);
        set_clock(0, 19, 28); Tick();                         // inside the margin, no gate item: stopped, and the player is told
        EXPECT(g_memory[speed] == 0);
        EXPECT(Count(g_toasts, "Time stopped | Case 2 waits for Progressive Case Gate [orange]") == 1);
        Tick(3); EXPECT(g_memory[speed] == 0); EXPECT(Count(g_toasts, "Time stopped") == 1);   // told once, not every tick
        WriteItems("seed gatetest\noption case_gates on\n1|Case 2 Missions|Ann\n"); Tick(2);
        EXPECT(g_memory[speed] == 12);                       // the item arrives: time moves again
        set_clock(1, 9, 59); Tick();                          // day 2 09:59, just before Case 3 at 10:00 on day 2: held again
        EXPECT(g_memory[speed] == 0); EXPECT(Count(g_toasts, "Case 3 waits") == 1);
        EXPECT(ApHandleCommand("gate 3 1")); Tick(); EXPECT(g_memory[speed] == 12);
        EXPECT(ApHandleCommand("clock")); EXPECT(ApHandleCommand("clock 0 8 30")); EXPECT(g_memory[g_fake_clock + 0x18] == 8);
        // a clock somebody else stopped is not this plugin's to restart
        g_memory[speed] = 0; Tick(2); EXPECT(g_memory[speed] == 0); g_memory[speed] = 12;
        // with the option off the clock is never held
        WriteItems("seed gatetest2\noption case_gates off\n"); set_clock(0, 19, 29); Tick(2); EXPECT(g_memory[speed] == 12);
        // unlinking while held gives the clock back
        WriteItems("seed gatetest3\noption case_gates on\n"); Tick(2); EXPECT(g_memory[speed] == 0);
        g_file_fresh = false; Tick(2); EXPECT(g_memory[speed] == 12); g_file_fresh = true;
        g_ap_option_case_gates = false;

        printf("== the Case 7 gate\n");
        {
            const uint32_t c64 = Mission("Case6-4", 1), c71 = Mission("Case7-1", 0);
            g_memory[c71 + 0x40] = 81566; g_memory[c71 + 0x44] = 291601; g_memory[c71 + 0x48] = 54000;
            g_memory[c71 + 0x81C] = c71; g_memory[c71 + 0x828] = 291601; g_memory[c71 + 0x82C] = 291601 + 54000;
            g_ap_watched_missions.clear(); g_toasts.clear();
            WriteItems("seed gate7test\noption case_gates on\n1|Case 2 Missions|A\n2|Case 3 Missions|A\n3|Case 4 Missions|A\n4|Case 5 Missions|A\n5|Case 6 Missions|A\n");
            set_clock(3, 12, 0); Tick(9);   /* rev6C: a relink now needs its three seconds of live play first */
            EXPECT(g_memory[c71 + 0x44] == 590000 && g_memory[c71 + 0x828] == 590000 && g_memory[c71 + 0x82C] == 590000 + 54000);   // parked
            EXPECT(g_memory[speed] == 12);                                   // Case 6-4 still running: the clock runs
            Mission("Case6-4", 2); Tick(2);
            EXPECT(g_memory[speed] == 0 && Count(g_toasts, "Case 7 waits for Progressive Case Gate [orange]") == 1);
            WriteItems("seed gate7test\noption case_gates on\n1|Case 2 Missions|A\n2|Case 3 Missions|A\n3|Case 4 Missions|A\n4|Case 5 Missions|A\n5|Case 6 Missions|A\n6|Case 7 Missions|A\n"); Tick(3);
            EXPECT(g_memory[speed] == 12 && g_memory[c71 + 0x44] == 291601 && g_memory[c71 + 0x828] == 291601);              // released, start put back
            Mission("Case7-1", 1); Tick(2); EXPECT(g_memory[speed] == 12);
            (void)c64;
        }
        printf("== the clock waits at the end of an unfinished case\n");
        {
            g_ap_option_case_gates = false; g_ap_watched_missions.clear(); g_toasts.clear();
            Mission("Zombrex1GiveZombrex", 2); Mission("Case1-1", 2); Mission("Case1-2", 1); Mission("Case1-3", 0);
            WriteItems("seed endtest\noption cases_never_expire on\n");
            set_clock(0, 16, 0); Tick(4); EXPECT(g_memory[speed] == 12);            // an hour before Case 1-2's end (17:00)
            set_clock(0, 16, 59); Tick(1); EXPECT(g_memory[speed] == 12);           // at its end, but only for a moment so far
            Tick(4); EXPECT(g_memory[speed] == 0); EXPECT(g_ap_held_case == 1);      // still there: the clock waits
            EXPECT(Count(g_toasts, "Time stopped | The clock waits until you finish Case 1-2 [orange]") == 0);   // told once it has lasted
            Tick(40); EXPECT(Count(g_toasts, "Time stopped | The clock waits until you finish Case 1-2 [orange]") == 1);
            Mission("Case1-2", 2); Tick(2); EXPECT(g_memory[speed] == 0);            // Case 1-3 has the same end: still waiting
            Mission("Case1-3", 2); Mission("Case1-4", 2); Mission("Case2-1", 0); Tick(2);
            EXPECT(g_memory[speed] == 12); EXPECT(g_ap_held_case == 0);              // Case 2-1 ends later: the clock runs
            // Katey's first dose: only in its own hour, and only while it is running
            Mission("Zombrex1GiveZombrex", 0); Mission("Case1-1", 0); set_clock(0, 6, 0); Tick(5); EXPECT(g_memory[speed] == 12);
            Mission("Zombrex1GiveZombrex", 1); set_clock(0, 7, 59); Tick(5); EXPECT(g_memory[speed] == 0);
            Mission("Zombrex1GiveZombrex", 2); Mission("Case1-1", 2); Tick(2); EXPECT(g_memory[speed] == 12);
            // a failed case is not the clock's to wait for
            Mission("Case2-1", 3); set_clock(0, 20, 29); Tick(6); EXPECT(g_memory[speed] == 12);
            // the tests that follow pretend clocks and cases that do not fit together: no story for the clock to wait for
            Mission("Zombrex1GiveZombrex", 3); g_ap_option_cases_full = false;
        }
        g_ap_option_case_gates = false;
        printf("== full timers\n");
        auto timer = [](const char* n, uint32_t st, uint32_t start, uint32_t len, uint32_t text = 80500) { uint32_t d = Mission(n, st); g_memory[d + 0x40] = text; g_memory[d + 0x88] = 3; g_memory[d + 0x44] = start; g_memory[d + 0x48] = len; g_memory[d + 0x81C] = d; g_memory[d + 0x828] = start; g_memory[d + 0x82C] = start + len; return d; };
        const uint32_t day1 = timer("Day1", 1, 0, 75600, 0), countdown = timer("CountDown", 1, 0, 104400, 221);
        const uint32_t c = timer("Case2-2", 1, 73800, 32400), sv = timer("WelcomeFamily", 1, 50000, 20000), zb = timer("GiveKateyZombrex1", 1, 25200, 3600);
        const uint32_t idle = timer("Case3-1", 0, 122400, 3600), nolen = timer("NoLength", 1, 100, 0);
        const uint32_t waiting = timer("Case1-3", 0, 25200, 36000), waiting_ok = timer("Case1-9", 0, 60000, 36000);
        const uint32_t waiting_short = timer("Case1-8", 0, 25200, 1800);
        const uint32_t waiting_fail = timer("Case2-2FailChase", 0, 25200, 36000); g_memory[waiting_fail + 0x88] = 8;
        g_ap_watched_missions.clear(); set_clock(0, 22, 0);   // 79200
        WriteItems("seed fulltest\n"); Tick(3);
        EXPECT(g_memory[c + 0x44] == 73800 && g_memory[sv + 0x44] == 50000);          // both options off: untouched
        WriteItems("seed fulltest\noption cases_never_expire on\n"); Tick(2);
        EXPECT(g_memory[c + 0x44] == 79200 && g_memory[c + 0x48] == 32400);
        EXPECT(g_memory[c + 0x82C] == 79200 + 32400 && g_memory[sv + 0x82C] == 70000);   // the real end moves with it; others keep theirs           // case pinned to now, length kept
        EXPECT(g_memory[sv + 0x44] == 50000);                                         // survivors not asked for
        EXPECT(g_memory[waiting + 0x44] == 79200 + 3600 - 36000);                     // waiting past its end: an hour is kept open
        EXPECT(g_memory[waiting_ok + 0x44] == 60000);                                 // waiting with time to spare: untouched
        EXPECT(g_memory[waiting_short + 0x44] == 79200 + 900 - 1800);                 // a short one: start stays behind the clock
        EXPECT(g_memory[waiting_fail + 0x44] == 25200);                               // a fail handler is left alone
        WriteItems("seed fulltest\noption cases_never_expire on\noption survivors_never_expire on\n"); set_clock(0, 23, 0); Tick(2);
        EXPECT(g_memory[c + 0x44] == 82800 && g_memory[sv + 0x44] == 82800);          // follows the clock
        EXPECT(g_memory[day1 + 0x44] == 0 && g_memory[countdown + 0x44] == 0);
        EXPECT(g_memory[day1 + 0x82C] == 75600 && g_memory[zb + 0x82C] == 28800 && g_memory[sv + 0x82C] == 82800 + 20000);          // the game's own housekeeping keeps its times
        EXPECT(g_memory[zb + 0x44] == 25200 && g_memory[idle + 0x44] == 122400 && g_memory[nolen + 0x44] == 100);
        EXPECT(g_memory[speed] == 12);                                                // the clock itself is never stopped for this
        set_clock(0, 22, 0); Tick(2); EXPECT(g_memory[c + 0x44] == 82800);            // never moved backwards
        Mission("Case2-2", 2); set_clock(1, 1, 0); Tick(2); EXPECT(g_memory[c + 0x44] == 82800 && g_memory[sv + 0x44] == 90000);   // finished: left alone
        printf("== time-outs are stopped at the game's own fail event\n");
        {
            WriteItems("seed fulltest\noption cases_never_expire on\noption survivors_never_expire on\n"); set_clock(1, 2, 0); Tick(2);   // 93600
            const uint32_t ev = 0x7000000; SafetyHookContext cx = {};
            cx.esi = ev;
            // a survivor mission the load has put back to its real end, now long past: saved
            g_memory[sv + 0x82C] = 70000; g_memory[sv + 0x44] = 50000; g_memory[ev + 0x2C] = sv + 0x800;
            ApOnFailEvent(cx);
            EXPECT(g_memory[ev + 0x2C] == 0 && g_memory[sv + 0x82C] == 93600 + 20000 && g_memory[sv + 0x44] == 93600);
            // the same mission failing with time still on its clock (the survivor died): the game's business
            g_memory[ev + 0x2C] = sv + 0x800; ApOnFailEvent(cx);
            EXPECT(g_memory[ev + 0x2C] == sv + 0x800 && g_memory[sv + 0x82C] == 93600 + 20000);
            // housekeeping missions, Zombrex missions and missions not running are never touched
            g_memory[day1 + 0x82C] = 75600; g_memory[ev + 0x2C] = day1 + 0x800; ApOnFailEvent(cx); EXPECT(g_memory[ev + 0x2C] == day1 + 0x800);
            g_memory[zb + 0x82C] = 28800; g_memory[ev + 0x2C] = zb + 0x800; ApOnFailEvent(cx); EXPECT(g_memory[ev + 0x2C] == zb + 0x800);
            g_memory[c + 0x82C] = 80000; g_memory[ev + 0x2C] = c + 0x800; ApOnFailEvent(cx); EXPECT(g_memory[ev + 0x2C] == c + 0x800);   // Case2-2 is finished (state 2)
            // with the survivors option off, their missions run out as normal
            g_ap_option_survivors_full = false; g_memory[sv + 0x82C] = 70000; g_memory[ev + 0x2C] = sv + 0x800; ApOnFailEvent(cx);
            EXPECT(g_memory[ev + 0x2C] == sv + 0x800 && g_memory[sv + 0x82C] == 70000);
            g_memory[ev + 0x2C] = 0; ApOnFailEvent(cx);   // an event with no mission: nothing happens
            // straight after the game starts the clock is not known yet: the hook finds it by itself
            g_ap_option_survivors_full = true; g_ap_clock = 0; g_ap_last_clock_search = GetTickCount();
            g_memory[sv + 0x82C] = 70000; g_memory[ev + 0x2C] = sv + 0x800; ApOnFailEvent(cx);
            EXPECT(g_memory[ev + 0x2C] == 0 && g_memory[sv + 0x82C] == 93600 + 20000 && g_ap_clock == g_fake_clock);
            Tick(); EXPECT(Count(g_log, "stopped 2 time-out(s); the latest was WelcomeFamily") == 1 && Count(g_log, "failure(s) through; the latest was WelcomeFamily") == 1);
        }
        g_ap_option_cases_full = g_ap_option_survivors_full = false;

        printf("== the second clock\n");
        {
            const uint32_t early = timer("BandEarly", 0, 70500, 20000), late = timer("BandLate", 0, 72000, 30000);
            const uint32_t next = timer("NextBand", 0, 130000, 20000), acase = timer("Case3-1", 0, 122400, 3600);
            const uint32_t before = timer("BeforeBand", 0, 69000, 20000), house = timer("BandHousekeeping", 0, 70600, 20000, 0);
            const uint32_t c22 = timer("Case2-2", 0, 70300, 36000);
            g_ap_watched_missions.clear();
            // Case 3's gate: its band is 122400 to 169200. Use fresh names placed in that band.
            const uint32_t b1 = timer("Band3Early", 0, 122500, 20000), b2 = timer("Band3Late", 0, 124000, 30000);
            const uint32_t b3 = timer("Band4", 0, 170000, 20000), bh = timer("Band3House", 0, 122600, 20000, 0), bc = timer("Case3-2", 0, 122400, 39600);
            const uint32_t pre = timer("PreCase4-1", 0, 122450, 3900), failer = timer("Band3Fail", 0, 122460, 900);
            g_memory[pre + 0x88] = 12; g_memory[failer + 0x88] = 8; g_memory[b2 + 0x88] = 4;
            WriteItems("seed clock2test\noption case_gates on\noption second_clock off\n1|Case 2 Missions|Ann\n"); set_clock(1, 9, 58); Tick(3);
            EXPECT(g_memory[speed] == 0);                                             // held for Case 3 at 122280
            g_fake_tick += 60000; Tick(2);
            EXPECT(g_memory[b1 + 0x44] == 122500);                                    // option off: nothing is opened
            WriteItems("seed clock2test\noption case_gates on\noption second_clock on\n1|Case 2 Missions|Ann\n"); Tick(2);
            EXPECT(g_memory[b1 + 0x44] == 122500);                                    // just started: the clock has not reached 122500 yet
            g_fake_tick += 20000; Tick();                                             // 20 s at 12 a second: 240 on, past 122500
            EXPECT(g_memory[b1 + 0x44] == 122279 && g_memory[b1 + 0x828] == 122279 && g_memory[b1 + 0x82C] == 122279 + 20000);
            EXPECT(g_memory[b2 + 0x44] == 124000);                                    // not yet
            EXPECT(g_memory[bh + 0x44] == 122600 && g_memory[bc + 0x44] == 122400 && g_memory[acase + 0x44] == 122400);   // housekeeping and cases: never
            g_fake_tick += 150000; Tick();                                            // another 1800: past 124000
            EXPECT(g_memory[b2 + 0x44] == 122279 && g_memory[b3 + 0x44] == 170000);
            EXPECT(g_memory[pre + 0x44] == 122450 && g_memory[failer + 0x44] == 122460);   // case preludes and fail handlers wait for their own trigger
            g_fake_tick += 6000000; Tick();                                           // a long wait: stops at the band's end, never into Case 4's
            EXPECT(g_ap_band_clock == 169199 && g_memory[b3 + 0x44] == 170000 && g_memory[next + 0x44] == 122279);   // 130000 is in this band too
            EXPECT(ApStateGet("band_clock_3") == 169199);                             // kept for after a load
            EXPECT(Count(g_log, "opened Band3Early") == 1 && Count(g_log, "opened Band3Late") == 1);
            // a hold that begins late, with the real clock already inside the band: missions behind the clock are left
            // to the game and nothing is "opened" over and over (seen in game on 1.35 as a log line twice a second)
            { const uint32_t due = timer("Band3Due", 0, 122450, 20000); g_ap_watched_missions.clear(); set_clock(1, 10, 5);   // 122700
              const size_t lines = g_log.size(); Tick(6);
              EXPECT(g_memory[due + 0x44] == 122450); size_t opened = 0; for (size_t i = lines; i < g_log.size(); ++i) if (g_log[i].find("opened") != std::string::npos) ++opened;
              EXPECT(opened == 0); set_clock(1, 9, 58); }
            EXPECT(ApHandleCommand("mission Band3Early")); EXPECT(ApHandleCommand("open Band4")); EXPECT(g_memory[b3 + 0x44] == 122279);
            (void)early; (void)late; (void)before; (void)house; (void)c22;
            g_ap_option_case_gates = false; g_ap_option_second_clock = false; Tick();
        }
        g_fake_clock = 0;
    }

    printf("== combo cards and moves\n");
    {
        auto byte_at = [](uint32_t a) { return (g_memory[a & ~3u] >> ((a & 3) * 8)) & 0xFF; };
        auto set_byte = [](uint32_t a, uint32_t v) { uint32_t& w = g_memory[a & ~3u]; w = (w & ~(0xFFu << ((a & 3) * 8))) | (v << ((a & 3) * 8)); };
        const uint32_t ids[15] = { 2236, 2226, 2238, 2240, 2232, 2229, 2227, 2230, 2231, 2225, 2235, 2234, 2228, 2237, 2233 };
        auto card = [&](int n) { return byte_at(kStats + 0x280 + 3 * n); };
        auto move = [&](uint32_t id) { for (int i = 0; i < 15; ++i) if (ids[i] == id) return g_memory[kStats + 0xDC + 0x1C * i + 0x14]; return 99u; };
        // before the tables exist nothing can be given: the item waits
        EXPECT(!ApGiveCardOrMove(kStats, true, 5) && !ApGiveCardOrMove(kStats, false, 15));
        for (int n = 0; n < 50; ++n) { set_byte(kStats + 0x280 + 3 * n, 0); set_byte(kStats + 0x280 + 3 * n + 1, 1); set_byte(kStats + 0x280 + 3 * n + 2, 0); }
        for (int i = 0; i < 15; ++i) { g_memory[kStats + 0xDC + 0x1C * i] = ids[i]; g_memory[kStats + 0xDC + 0x1C * i + 0x14] = 0; }
        set_byte(kStats + 0x280 + 3 * 2, 1); g_memory[kStats + 0xDC + 0x14] = 1;                 // Chuck starts with Molotov and Backdrop
        EXPECT(ApHandleCommand("card 5")); EXPECT(card(5) == 1 && card(4) == 0 && card(6) == 0 && byte_at(kStats + 0x280 + 16) == 1);
        EXPECT(ApHandleCommand("move 15")); EXPECT(move(2240) == 1 && move(2238) == 0);
        EXPECT(!ApGiveCardOrMove(kStats, true, 50) && !ApGiveCardOrMove(kStats, false, 14));    // no card 50; no move 14 (text 2239 does not exist)
        set_byte(kStats + 0x280 + 15, 0); g_memory[kStats + 0xDC + 0x1C * 3 + 0x14] = 0;         // take the two test ones back
        // once the player has looked at his cards in the pause menu their NEW mark is gone; items must still arrive
        set_byte(kStats + 0x280 + 3 * 2 + 1, 0); EXPECT(ApGiveCardOrMove(kStats, true, 9) && card(9) == 1 && byte_at(kStats + 0x280 + 28) == 1);
        set_byte(kStats + 0x280 + 27, 0);
        // options off: items are handed over, and nothing else is touched
        WriteItems("seed cardtest\n1|Combo Card: Gem Blower|Ann\n2|Move: Curb Stomp|Ann\n"); Tick(3);
        EXPECT(card(5) == 1 && move(2240) == 1 && ApStateGet("card_5") == 1 && ApStateGet("move_15") == 1);
        set_byte(kStats + 0x280 + 3 * 7, 1); Tick(2); EXPECT(card(7) == 1);                     // a card from the game itself stays
        set_byte(kStats + 0x280 + 15, 0); g_memory[kStats + 0xDC + 0x1C * 3 + 0x14] = 0; Tick(2);
        EXPECT(card(5) == 1 && move(2240) == 1);                                                // an older save lost them: put back
        // options on: what he had at first sight stays; anything the game teaches afterwards is undone
        WriteItems("seed cardtest2\noption combo_cards_as_items on\noption moves_as_items on\n"); Tick(3);
        EXPECT(card(2) == 1 && card(7) == 1 && card(5) == 1 && move(2236) == 1 && move(2240) == 1);   // all noted as his own
        set_byte(kStats + 0x280 + 3 * 3, 1); g_memory[kStats + 0xDC + 0x1C * 2 + 0x14] = 1; Tick(2);   // a level-up teaches Pole Weapon and DDT
        EXPECT(card(3) == 0 && move(2238) == 0);
        // the game's announcement of a reward that is taken back is switched off for that one line, then put back
        { SafetyHookContext cx = {}; cx.esp = 0x5000000; cx.ebp = 1; const uint32_t flag = 0x5000000 + 0x1DC;
          g_memory[flag] = 0; cx.eax = 3146; ApOnRewardNotice(cx); EXPECT(g_memory[flag] == 1);      // a card, and cards are items here
          cx.ebp = 0; ApOnLevelNotice(cx); EXPECT(g_memory[flag] == 0);                               // the next level is announced as usual
          cx.ebp = 1; cx.eax = 3147; ApOnRewardNotice(cx); EXPECT(g_memory[flag] == 1); g_memory[flag] = 0;
          cx.eax = 3119; ApOnRewardNotice(cx); EXPECT(g_memory[flag] == 1); g_memory[flag] = 0;        // a stat, and stats are held
          g_ap_option_level_stats = true; ApOnRewardNotice(cx); EXPECT(g_memory[flag] == 0); g_ap_option_level_stats = false;
          g_ap_option_cards_items = false; cx.eax = 3146; ApOnRewardNotice(cx); EXPECT(g_memory[flag] == 0); g_ap_option_cards_items = true;
          cx.eax = 3102; ApOnRewardNotice(cx); EXPECT(g_memory[flag] == 0);                            // anything else is left alone
          // a later, unrelated call must not have its flag rewritten
          cx.eax = 3146; ApOnRewardNotice(cx); g_memory[flag] = 1; cx.ebp = 5; ApOnLevelNotice(cx); EXPECT(g_memory[flag] == 1); g_memory[flag] = 0; }
        WriteItems("seed cardtest2\noption combo_cards_as_items on\noption moves_as_items on\n1|Combo Card: Pole Weapon|Bob\n2|Move: DDT|Bob\n"); Tick(3);
        EXPECT(card(3) == 1 && move(2238) == 1); Tick(3); EXPECT(card(3) == 1 && move(2238) == 1);
        g_ap_option_cards_items = g_ap_option_moves_items = false;
    }

    printf("== research commands\n");
    EXPECT(ApHandleCommand("timers"));
    g_memory[kStats + 0x5C] = 4; EXPECT(ApHandleCommand("slots")); EXPECT(ApHandleCommand("slots health 6")); EXPECT(g_memory[kStats + 0x5C] == 6);
    EXPECT(ApHandleCommand("slots health 99")); EXPECT(g_memory[kStats + 0x5C] == 6); EXPECT(ApHandleCommand("pattern 01 51 20 01"));

    printf("== the main menu is not live: a DeathLink that comes there is dropped, and old mission addresses are forgotten\n");
    { WriteItems("seed menutest\n"); g_memory[bridge_instance + 0x08] = 1; Tick(8); EXPECT(g_ap_was_live);
      g_ap_mission_by_name["Case7-1"] = 0x12345678;
      g_stats_now = 0; g_memory[bridge_instance + 0x08] = 0; Tick(4);
      EXPECT(!g_ap_was_live); EXPECT(g_ap_mission_by_name.count("Case7-1") == 0 || g_ap_mission_by_name["Case7-1"] != 0x12345678);
      g_memory[kStats + kStatsHealth] = FloatToBits(400.0f);
      EXPECT(ApHandleCommand("deathlink Bob died at the menu.")); EXPECT(!g_ap_deathlink_pending);
      g_stats_now = kStats; Tick(2); g_memory[bridge_instance + 0x08] = 1; Tick(10);
      EXPECT(g_ap_was_live); EXPECT(BitsToFloat(g_memory[kStats + kStatsHealth]) == 400.0f); }

    printf("== printlog: the game's debug texts, with their values filled in\n");
    { const auto poke = [](uint32_t at, const std::string& text) {      // text into pretend memory, 4 bytes at a time
          for (size_t i = 0; i <= text.size(); i += 4) { uint32_t four = 0;
              for (size_t j = 0; j < 4 && i + j < text.size(); ++j) four |= static_cast<uint32_t>(static_cast<unsigned char>(text[i + j])) << (8 * j);
              g_memory[at + static_cast<uint32_t>(i)] = four; } };
      poke(0x500000, "Door %s is %d of %u (%x) %5.2f%% done\n"); poke(0x500100, "LoadingBay");
      char text[240]; EXPECT(ApReadPrintText(0x500100, text, sizeof(text)) == 10 && std::string(text) == "LoadingBay");
      EXPECT(ApReadPrintText(0x20, text, sizeof(text)) == 0); EXPECT(ApReadPrintText(0x777000, text, sizeof(text)) == 0);
      const double half = 12.5; uint32_t bits[2]; memcpy(bits, &half, sizeof(bits));
      const uint32_t values[] = { 0x500100, static_cast<uint32_t>(-3), 7, 255, bits[0], bits[1] };
      char format[200]; ApReadPrintText(0x500000, format, sizeof(format));
      ApFormatPrint(format, values, 6, text, sizeof(text));
      EXPECT(std::string(text) == "Door LoadingBay is -3 of 7 (FF) 12.5% done ");
      ApFormatPrint("%s %s %d", values, 1, text, sizeof(text)); EXPECT(std::string(text) == "LoadingBay ? 0");   // values run out
      ApFormatPrint("100%", values, 0, text, sizeof(text)); EXPECT(std::string(text) == "100");
      char tiny[8]; ApFormatPrint("abcdefghijklmnop", values, 0, tiny, sizeof(tiny)); EXPECT(std::string(tiny) == "abcdefg");
      // through the hook: id and level first, then the text and its values; only texts with the word asked for
      EXPECT(ApHandleCommand("printlog 12345")); EXPECT(!g_ap_print_hooked);              // not in the game's code
      char command[64]; snprintf(command, sizeof(command), "printlog %X DOOR", static_cast<unsigned>(g_exe_start + 0x100));
      EXPECT(ApHandleCommand(command)); EXPECT(g_ap_print_hooked);
      const uint32_t stack = 0x600000; uint32_t frame[] = { 0xAAAA, 3, 1, 0x500000, 0x500100, 1, 2, 3, bits[0], bits[1] };
      for (int i = 0; i < 10; ++i) g_memory[stack + 4 * i] = frame[i];
      SafetyHookContext context = {}; context.esp = stack;
      ApOnPrint(context); ApOnPrint(context);                                               // the same twice: kept once
      poke(0x500200, "nothing about it"); g_memory[stack + 12] = 0x500200; ApOnPrint(context);
      const size_t before_logs = g_log.size(); ApFlushPrintLog();
      EXPECT(g_log.size() == before_logs + 1 && g_log.back() == "game: Door LoadingBay is 1 of 2 (3) 12.5% done ");
      EXPECT(ApHandleCommand("printlog off")); EXPECT(!g_ap_print_hooked); }

    printf("== a held clock stays held through a load, and through closing the game and starting it again\n");
    {
        const uint32_t speed = 0x400000 + 0x950D00;
        auto set_clock = [](uint32_t d, uint32_t h, uint32_t m) { g_memory[g_fake_clock + 0x14] = d; g_memory[g_fake_clock + 0x18] = h; g_memory[g_fake_clock + 0x1C] = m; g_memory[g_fake_clock + 0x20] = 0; };
        // ticks on which the clock ran, from now until play has been live again for a while
        auto ran_through_load = [&]() { g_memory[bridge_instance + 0x08] = 0; Tick(4); g_memory[bridge_instance + 0x08] = 1;
            int ran = 0; for (int i = 0; i < 16; ++i) { Tick(); ran += g_memory[speed] != 0; } return ran; };
        // as when the game has just been started: nothing in the plugin's memory, the game's own clock speed
        auto game_restarted = [&]() { g_memory[bridge_instance + 0x08] = 0; Tick(2);
            g_ap_held_case = 0; g_ap_story_due_since = 0; g_ap_clock_stopped_by_us = false; g_memory[speed] = 12;
            g_ap_watched_missions.clear(); g_ap_mission_by_name.clear(); g_ap_clock = 0; g_ap_last_clock_search = 0;
            int ran = 0; for (int i = 0; i < 4; ++i) { Tick(); ran += g_memory[speed] != 0; }     // the menu and the load
            g_memory[bridge_instance + 0x08] = 1;
            for (int i = 0; i < 16; ++i) { Tick(); ran += g_memory[speed] != 0; } return ran; };
        g_fake_clock = 0x6000000; g_stats_now = kStats; g_ap_option_area_keys = false; g_ap_option_case_gates = false;
        g_ap_watched_missions.clear(); g_toasts.clear(); g_memory[speed] = 12; g_memory[bridge_instance + 0x08] = 1;
        // the end of a case
        Mission("Zombrex1GiveZombrex", 2); Mission("Case1-1", 2); Mission("Case1-2", 1); Mission("Case1-3", 0);
        WriteItems("seed holdload\noption cases_never_expire on\n");
        set_clock(0, 16, 0); Tick(10); EXPECT(g_ap_was_live && g_memory[speed] == 12 && ApStateGet("held_case") == 0);
        EXPECT(ran_through_load() == 0 || g_memory[speed] == 12);                    // nothing held: a load leaves the clock alone
        EXPECT(g_memory[speed] == 12);
        set_clock(0, 16, 59); Tick(6); EXPECT(g_memory[speed] == 0 && g_ap_held_case == 1 && ApStateGet("held_case") == 1);
        EXPECT(ran_through_load() == 0); EXPECT(g_ap_held_case == 1);                // a load: not one tick of running clock
        EXPECT(game_restarted() == 0); EXPECT(g_ap_held_case == 1 && g_memory[speed] == 0);   // the game closed and started again
        Mission("Case1-2", 2); Mission("Case1-3", 2); Mission("Case1-4", 2); Mission("Case2-1", 0); Tick(2);
        EXPECT(g_memory[speed] == 12 && ApStateGet("held_case") == 0);               // finished: it runs, and that is kept too
        EXPECT(game_restarted() == 20);                                              // nothing held: the clock is never touched
        Mission("Zombrex1GiveZombrex", 3); g_ap_option_cases_full = false;
        // a case gate
        WriteItems("seed holdload2\noption case_gates on\n");
        set_clock(0, 19, 28); Tick(4); EXPECT(g_memory[speed] == 0 && g_ap_held_case == 2 && ApStateGet("held_case") == 2);
        EXPECT(ran_through_load() == 0); EXPECT(game_restarted() == 0); EXPECT(g_ap_held_case == 2);
        // the Case 7 gate, which goes by the missions: a load must not let it go for a moment, or say it twice
        Mission("Case6-4", 2); Mission("Case7-1", 0); g_ap_watched_missions.clear(); g_toasts.clear();
        WriteItems("seed holdload3\noption case_gates on\n1|Case 2 Missions|A\n2|Case 3 Missions|A\n3|Case 4 Missions|A\n4|Case 5 Missions|A\n5|Case 6 Missions|A\n");
        set_clock(3, 12, 0); Tick(6); EXPECT(g_memory[speed] == 0 && g_ap_held_case == 7 && Count(g_toasts, "Case 7 waits") == 1);
        EXPECT(ran_through_load() == 0); EXPECT(g_ap_held_case == 7 && Count(g_toasts, "Case 7 waits") == 1);
        // the client goes away at the menu: a normal game gets its clock back
        g_memory[bridge_instance + 0x08] = 0; Tick(2); EXPECT(g_memory[speed] == 0);
        g_file_fresh = false; Tick(2); EXPECT(g_memory[speed] == 12); g_file_fresh = true;
        g_memory[bridge_instance + 0x08] = 1; Mission("Case6-4", 1); g_ap_option_case_gates = false;
        WriteItems("seed holdload4\n"); Tick(8); EXPECT(g_memory[speed] == 12);
    }
    printf("== a film at the cinema cannot move a stopped clock on, nor carry it past the point where it has to wait\n");
    {
        auto set_clock = [](uint32_t d, uint32_t h, uint32_t m, uint32_t s) { g_memory[g_fake_clock + 0x14] = d; g_memory[g_fake_clock + 0x18] = h; g_memory[g_fake_clock + 0x1C] = m; g_memory[g_fake_clock + 0x20] = s; };
        auto reads = []() { return ((g_memory[g_fake_clock + 0x14] * 24 + g_memory[g_fake_clock + 0x18]) * 60 + g_memory[g_fake_clock + 0x1C]) * 60 + g_memory[g_fake_clock + 0x20]; };
        Mission("Zombrex1GiveZombrex", 2); Mission("Case1-1", 2); Mission("Case1-2", 2); Mission("Case1-3", 2); Mission("Case1-4", 2); Mission("Case2-1", 0);
        WriteItems("seed film\noption case_gates on\noption cases_never_expire on\n");
        g_memory[bridge_instance + 0x08] = 1; set_clock(0, 19, 28, 24); Tick(12);
        EXPECT(g_ap_held_case == 2); ApClockFrame(); EXPECT(reads() == 70104);
        set_clock(0, 20, 30, 24); ApClockFrame(); EXPECT(reads() == 70104);              // exactly what happened on 2026-12-19
        Tick(2); EXPECT(g_ap_held_case == 2 && reads() == 70104);
        set_clock(0, 8, 0, 0); ApClockFrame(); EXPECT(reads() == 28800);                 // backwards (a load): left alone
        Tick(2); EXPECT(g_ap_held_case == 0);
        set_clock(0, 19, 0, 0); g_ap_clock_wall = -1; ApClockFrame(); Tick(2); ApClockFrame();   // not held yet, half an hour before
        EXPECT(g_ap_held_case == 0 && g_ap_clock_wall == 70200 - 120);
        set_clock(0, 20, 2, 0); ApClockFrame(); EXPECT(reads() == 70080);                // cut short where Case 2 has to wait
        Tick(2); EXPECT(g_ap_held_case == 2);
        // with the gate in: free to go on to the end of Case 2-1 and no further
        WriteItems("seed film\noption case_gates on\noption cases_never_expire on\n1|Case 2 Missions|A\n"); Tick(3);
        EXPECT(g_ap_held_case == 0 && g_ap_clock_wall == 73800 - 120);
        set_clock(0, 19, 29, 0); g_ap_clock_wall = -1; ApClockFrame(); Tick(2); ApClockFrame();
        set_clock(0, 20, 0, 0); ApClockFrame(); EXPECT(reads() == 72000);                // a jump that passes nothing: allowed
        set_clock(0, 21, 2, 0); ApClockFrame(); EXPECT(reads() == 73680);
        // a waiting mission whose time has passed is kept open in its running copy too (Case 2-1 failed there on 2026-12-19)
        {
            const uint32_t def = g_ap_mission_by_name["Case2-1"], copy = def + 0x800;
            g_memory[def + 0x40] = 81555; g_memory[def + 0x44] = 70200; g_memory[def + 0x48] = 3600; g_memory[def + 0x88] = 1;
            g_memory[def + 0x104] = copy; g_memory[copy + 0x1C] = def; g_memory[copy + 0x28] = 70200; g_memory[copy + 0x2C] = 73800;
            const uint32_t clock_now = 73824; set_clock(0, 20, 30, 24); ApKeepTimersFull(GetTickCount());
            EXPECT(g_memory[copy + 0x2C] == clock_now + 1800 && g_memory[copy + 0x28] < clock_now);
            g_memory[def + 0x40] = 0;
        }
        // a time the story itself sets is never undone (Katey's first dose puts it at 9:00)
        Mission("Zombrex1GiveZombrex", 1); set_clock(0, 7, 58, 0); g_ap_clock_wall = -1; ApClockFrame(); Tick(6); ApClockFrame();
        EXPECT(g_ap_held_case == 1);
        set_clock(0, 9, 0, 0); ApClockFrame(); EXPECT(reads() == 32400);
        // not in play, or the client gone: the clock is the game's own
        Mission("Zombrex1GiveZombrex", 2); set_clock(0, 19, 28, 24); Tick(2); g_memory[bridge_instance + 0x08] = 0; Tick(2);
        ApClockFrame(); set_clock(0, 20, 30, 24); ApClockFrame(); EXPECT(reads() == 73824);
        g_memory[bridge_instance + 0x08] = 1; g_file_fresh = false; Tick(2); ApClockFrame(); set_clock(0, 21, 45, 0); ApClockFrame(); EXPECT(reads() == 78300);
        g_file_fresh = true; Mission("Zombrex1GiveZombrex", 3); g_ap_option_cases_full = false; g_ap_option_case_gates = false; WriteItems("seed film2\n"); Tick(8);
    }
    printf("== the message names everything a case waits for\n");
    {
        g_ap_option_area_keys = true; g_ap_keys_in = 0;
        const std::string all = ApCaseWaitsFor(1, false);
        EXPECT(all.find("South Plaza Key") != std::string::npos && all.find("Americana Casino Key") != std::string::npos && all.find("Fortune City Key") != std::string::npos && all.find("Gate") == std::string::npos);
        for (int i = 0; i < 8; ++i) if (std::string(kApAreaKeys[i].item) == "Americana Casino Key") g_ap_keys_in |= 1u << i;
        EXPECT(ApCaseWaitsFor(1, false).find("Americana") == std::string::npos && ApCaseWaitsFor(1, false).find("South Plaza Key") != std::string::npos);
        g_ap_keys_in = 0; EXPECT(ApCaseWaitsFor(7, true).find("Progressive Case Gate, ") == 0 && ApCaseWaitsFor(7, true).find(" more") != std::string::npos);
        g_ap_keys_in = 0xFFFFFFFFu; EXPECT(ApCaseWaitsFor(2, true) == "Progressive Case Gate");
        g_ap_option_area_keys = false; g_ap_keys_in = 0;
    }
    printf("== the teleport works with area keys off: reaching the safe house is noted whatever the options\n");
    {
        g_ap_option_area_keys = false; g_ap_state.erase("reached_safehouse"); g_toasts.clear();
        g_ap_level = "safehouse"; g_ap_level_read_at = GetTickCount(); Tick(2);
        EXPECT(ApStateGet("reached_safehouse") == 1);
        g_ap_level = "royal_flush"; g_ap_level_read_at = GetTickCount();
        g_ap_warp_asked_at = GetTickCount(); InterlockedExchange(&g_ap_warp_wanted, 2); ApDoWarp();
        EXPECT(Count(g_toasts, "Not until you reach the safe house") == 0);
        g_ap_level = ""; g_ap_level_read_at = 0;
    }
    printf("== a check the outbox would not take is written a moment later\n");
    {
        WriteItems("seed busybox\n"); Tick(8);
        g_fail_outbox_opens = 2; ApSendLine("Late Check Test"); EXPECT(!Outbox("Late Check Test"));
        Tick(1); EXPECT(!Outbox("Late Check Test"));        // still busy
        Tick(1); EXPECT(Outbox("Late Check Test"));         // free again: written, once
        ApSendLine("Late Check Test"); Tick(2);
        const std::string all = ReadAll(("/tmp/aptest/dr2_ap_seeds/" + g_ap_seed + "/dr2_ap_outbox.txt").c_str());
        EXPECT(all.find("Late Check Test") == all.rfind("Late Check Test"));
    }
    printf("== a save loaded while the client was away is noticed when it is back\n");
    {
        WriteItems("seed awayload\n"); g_memory[bridge_instance + 0x08] = 1; Tick(8); EXPECT(g_ap_was_live);
        g_ap_mission_by_name["Case7-1"] = 0x12345678;          // an address from before the load
        g_file_fresh = false; Tick(2); g_file_fresh = true; Tick(1);
        EXPECT(!g_ap_was_live);                                  // back, but live play is found afresh first
        Tick(8); EXPECT(g_ap_was_live);
        EXPECT(g_ap_mission_by_name.count("Case7-1") == 0 || g_ap_mission_by_name["Case7-1"] != 0x12345678);
    }
    printf("\noutbox:\n%s\nstate:\n%s\n", ReadAll("/tmp/aptest/dr2_ap_seeds/123-AB_c/dr2_ap_outbox.txt").c_str(), ReadAll("/tmp/aptest/dr2_ap_seeds/123-AB_c/dr2_ap_state.txt").c_str());
    printf(g_failed ? "%d CHECK(S) FAILED\n" : "ALL CHECKS PASSED\n", g_failed);
    return g_failed ? 1 : 0;
}

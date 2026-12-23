// DR2AP - the Archipelago side of the plugin. Included by Core.cpp (it uses Core.cpp's helpers).
//
// Files, all in the game folder (the client writes the first and last, the plugin writes the rest):
//   dr2_ap_items.txt                      seed, options, tally lines, then "<index>|<item name>|<sender>" for every item
//   dr2_ap_seeds\<seed>\dr2_ap_outbox.txt  one found location per line, and "GOAL: ..." lines
//   dr2_ap_seeds\<seed>\dr2_ap_state.txt   this multiworld's counters ("key value" per line)
//   dr2_ap_deaths.txt                     one line per death, for DeathLink
//   dr2_ap_live.txt                       Chuck's stats, rewritten every two seconds while the game is live (tracker page)
//   dr2_ap_in.txt                         commands: deathlink <text>, found <text>, sendcheck <location>, regive <n>
//
// The plugin only acts while the items file is fresh (the client touches it every second), so a normal
// playthrough without the client is never touched.

#include "Tables.h"

#include <map>
#include <set>
#include <vector>

// ---------------------------------------------------------------- what the game told us
// Game messages arrive on the game's own threads. They are boiled down to small events here and
// handled later by the plugin's thread.

static const uint32_t kApBonusPosterSprayed = 2911, kApBonusGiftForKatey = 3145;   // label ids in the game's text table
enum { kApEventSurvivor = 1, kApEventKeyItem, kApEventDeath, kApEventLevel, kApEventBonus };

struct ApEvent {
    int type;
    int a;          // Survivor: status. KeyItem: item id. Death: how it was seen. Level: the new level.
    int b;          // Spare.
    char text[40];  // Survivor: internal name.
};

static const size_t kApEventRingSize = 256;
static ApEvent g_ap_events[kApEventRingSize];
static size_t g_ap_event_head;
static size_t g_ap_event_tail;
static volatile LONG g_ap_event_lock;

static volatile LONG g_ap_activity;      // Set when a message shows the game is being played (not sitting in a menu).
static volatile LONG g_ap_self_giving;   // Set while the plugin itself hands out a key item, so it is not counted as found.
static volatile LONG g_ap_player;        // The player object (changes with every launch and every loaded save).

static const uintptr_t kPlayerVtableOffset = 0x89A720;       // 0x00C9A720
static const uintptr_t kMissionDefinitionVtable = 0x88F0CC;  // 0x00C8F0CC: what every mission definition starts with
static const uintptr_t kDeathMessageCallerOffset = 0x53E4F;  // where the "player died" message is sent from

static void ApPushEvent(int type, int a, int b, const char* text) {
    while (InterlockedExchange(&g_ap_event_lock, 1) != 0)
        YieldProcessor();

    const size_t next = (g_ap_event_head + 1) % kApEventRingSize;
    if (next != g_ap_event_tail) {
        ApEvent& event = g_ap_events[g_ap_event_head];
        event.type = type;
        event.a = a;
        event.b = b;
        event.text[0] = '\0';
        if (text != nullptr)
            strncpy_s(event.text, sizeof(event.text), text, _TRUNCATE);
        g_ap_event_head = next;
    }

    InterlockedExchange(&g_ap_event_lock, 0);
}

static bool ApPopEvent(ApEvent* out) {
    while (InterlockedExchange(&g_ap_event_lock, 1) != 0)
        YieldProcessor();

    const bool available = g_ap_event_tail != g_ap_event_head;
    if (available) {
        *out = g_ap_events[g_ap_event_tail];
        g_ap_event_tail = (g_ap_event_tail + 1) % kApEventRingSize;
    }

    InterlockedExchange(&g_ap_event_lock, 0);
    return available;
}

static bool ApIsPlayerObject(uint32_t address) {
    uint32_t vtable = 0;
    return address >= 0x10000 && SafeRead32(address, &vtable) && vtable == g_exe_start + kPlayerVtableOffset;
}

// Called from the message hook for every message the game sends. Must stay quick and must not block.
static void ApOnGameMessage(uint32_t kind, uint32_t caller, uint32_t message, const uint32_t* carried) {
    switch (kind) {
    case 0x63: {
        // Survivor event: [0] = the survivor's record, [1] = status (0 joined, 2 rescued). Name at record + 0x18.
        const uint32_t record = carried[0];
        const uint32_t status = carried[1];
        if (record < 0x10000 || status > 16)   // 0 joined, 2 rescued; the others are logged to learn them
            break;

        char name[40];
        bool found = ReadTextAt(record + 0x18, name, sizeof(name));
        if (!found || strncmp(name, "srv_", 4) != 0) {
            uint32_t pointer = 0;
            found = SafeRead32(record + 0x18, &pointer) && ReadTextAt(pointer, name, sizeof(name));
        }
        if (found && strncmp(name, "srv_", 4) == 0) {
            ApPushEvent(kApEventSurvivor, static_cast<int>(status), 0, name);
            InterlockedExchange(&g_ap_activity, 1);
        }
        break;
    }
    case 0x13:
        // Key item received: [0] = the item's id (85001 = Zombrex).
        if (carried[0] >= 85000 && carried[0] < 86000 && g_ap_self_giving == 0)
            ApPushEvent(kApEventKeyItem, static_cast<int>(carried[0]), 0, nullptr);
        break;
    case 0x06:
        if (caller == g_exe_start + kDeathMessageCallerOffset)
            ApPushEvent(kApEventDeath, 0, 0, nullptr);
        break;
    case 0x1A:
        // Health changed: [0] = player, [1] = old, [2] = new (floats).
        if (ApIsPlayerObject(carried[0])) {
            InterlockedExchange(&g_ap_player, static_cast<LONG>(carried[0]));
            InterlockedExchange(&g_ap_activity, 1);
            if (BitsToFloat(carried[2]) <= 0.0f && BitsToFloat(carried[1]) > 0.0f)
                ApPushEvent(kApEventDeath, 1, 0, nullptr);
        }
        break;
    case 0x5F:
        // A PP bonus notice: [0] = the id of the label it shows, [1] = the PP, repeated at [5]. Seen 2026-11-16:
        // 2911 "POSTER SPRAYED BONUS!" (1,000) and 3145 "GIFT FOR KATEY BONUS!" (15,000).
        if ((carried[0] == kApBonusPosterSprayed || carried[0] == kApBonusGiftForKatey) && carried[1] != 0 && carried[1] == carried[5])
            ApPushEvent(kApEventBonus, static_cast<int>(carried[0]), 0, nullptr);
        break;
    case 0x62:
        // Level up: [0] = text id 3102 ("LEVEL UP"). The number at [2] is NOT the new level (seen 2026-11-17:
        // it read 8 when Chuck reached level 6, and "Reach Level 7" and 8 went out wrongly). The level is read
        // from the stats block instead; see ApCheckLevel.
        break;
    default:
        break;
    }
}

// ---------------------------------------------------------------- clothing
// The game puts clothes on through one routine: WearClothing(player, clothing definition, flag). The naked
// trap calls it with the "NakedOutfitDispenser" outfit. A clothing definition starts with 0x00C8D870 and
// keeps its name as text at +0x18 (seen on every launch, 2026-11-15), so the name's place in memory gives
// the definition away. (An earlier build hooked the routine to learn these; that hook is gone.)

static const uintptr_t kWearClothingFunction = 0x236DA0;   // 0x00636DA0, caller cleans up the stack
static const uintptr_t kClothingVtableOffset = 0x88D870;   // 0x00C8D870 (was written as 0x48D870 until 1.48: wrong)
static const char* const kNakedOutfitName = "NakedOutfitDispenser";
static uint32_t g_ap_naked_def;

static bool ApIsClothingDefinition(uint32_t address) {
    uint32_t vtable = 0;
    // Seen 2026-11-24: the "NakedOutfitDispenser" definition starts with 0x00C8D870. An older build matched
    // 0x0088D870 and reported finds on 2026-11-18, so both are taken until that is understood.
    return address >= 0x10000 && SafeRead32(address, &vtable)
        && (vtable == g_exe_start + kClothingVtableOffset || vtable == g_exe_start + 0x48D870);
}

static uint32_t ApFindClothingDefinition(const char* name) {
    const size_t length = strlen(name);

    FindText(name);
    std::vector<uint32_t> texts;
    for (size_t i = 0; i < g_result_count && i < 32; ++i)
        texts.push_back(static_cast<uint32_t>(g_results[i]));

    for (const uint32_t text : texts) {
        unsigned char after = 1;
        if (text % 4 != 0 || text < 0x10018 || !ApIsClothingDefinition(text - 0x18))
            continue;
        if (SafeCopy(text + length, &after, 1) != 1 || after != 0)
            continue;

        Log("AP: \"%s\" definition found at 0x%08X", name, text - 0x18);
        return text - 0x18;
    }

    Log("AP: no clothing definition named \"%s\" was found (%u place(s) hold that text)", name, static_cast<unsigned int>(texts.size()));
    return 0;
}

// ---------------------------------------------------------------- mission scripts
// The game keeps every mission as a tree of parts ("nodes") in memory. Found 2026-11-15:
//   node: +0x00 what kind of part it is, +0x0C first child, +0x10 next sibling, +0x14 parent,
//         +0x1C its name (text, up to 32 characters), +0x3C the name's length
//   mission definition (the top of a tree): +0x44 start time, +0x48 duration,
//         +0x104 its running copy ("instance"); instance + 0x20 = the mission system itself
//   0x007071F0: RunChildren(this = node, mission system, instance, player number, 0) runs every action under a node.
// The mod's own mission (AP_Bridge) holds one named part per trap, so running that part is the trap.

static const uintptr_t kRunChildrenFunction = 0x3071F0;       // 0x007071F0

static bool ApIsMissionDefinition(uint32_t address) {
    uint32_t vtable = 0;
    return address >= 0x10000 && SafeRead32(address, &vtable) && vtable == g_exe_start + kMissionDefinitionVtable;
}

static std::map<std::string, uint32_t> g_ap_nodes;  // Script parts already found, by name.
static std::set<std::string> g_ap_missing_nodes;    // Names already reported as missing (so the log says it once).
static DWORD g_ap_last_node_search;
static int g_ap_node_search_misses;

// Finds a part of a mission script by its exact name. Searches memory the first time, then remembers.
static uint32_t ApFindScriptNode(const char* name) {
    const size_t length = strlen(name);
    if (length == 0 || length > 31)
        return 0;

    const auto known = g_ap_nodes.find(name);
    if (known != g_ap_nodes.end()) {
        char text[40];
        uint32_t vtable = 0;
        if (SafeRead32(known->second, &vtable) && IsInExe(vtable) && ReadTextAt(known->second + 0x1C, text, sizeof(text)) && strcmp(text, name) == 0)
            return known->second;
        g_ap_nodes.erase(known);
    }

    // Searching all of memory takes a moment (the game can hitch), so a name that was missing is looked for
    // again after 5 seconds at first and then only once a minute. Without the mod's data file installed
    // nothing is ever found, and the game must not pay for that every few seconds.
    const DWORD wait = g_ap_node_search_misses < 6 ? 5000 : 60000;
    if (g_ap_missing_nodes.count(name) != 0 && GetTickCount() - g_ap_last_node_search < wait)
        return 0;
    g_ap_last_node_search = GetTickCount();

    FindText(name);
    std::vector<uint32_t> texts;
    for (size_t i = 0; i < g_result_count && i < 64; ++i)
        texts.push_back(static_cast<uint32_t>(g_results[i]));

    for (const uint32_t text_address : texts) {
        if (text_address % 4 != 0 || text_address < 0x1C)
            continue;

        const uint32_t node = text_address - 0x1C;
        uint32_t vtable = 0, name_length = 0;
        unsigned char after = 1;
        if (!SafeRead32(node, &vtable) || !IsInExe(vtable))
            continue;
        if (!SafeRead32(node + 0x3C, &name_length) || name_length != length)
            continue;  // A longer name that merely starts the same way.
        if (SafeCopy(text_address + length, &after, 1) != 1 || after != 0)
            continue;

        g_ap_nodes[name] = node;
        g_ap_missing_nodes.erase(name);
        g_ap_node_search_misses = 0;
        Log("AP: script part \"%s\" is at 0x%08X", name, node);
        return node;
    }

    if (g_ap_node_search_misses < 1000)
        ++g_ap_node_search_misses;
    if (g_ap_missing_nodes.insert(name).second)
        Log("AP: script part \"%s\" was not found", name);
    return 0;
}

// Runs every action under the named script part. Returns false if it could not be done right now.
static bool ApFireScriptNode(const char* name, bool quiet = false) {
    const uint32_t node = ApFindScriptNode(name);
    if (node == 0)
        return false;

    // Walk up to the mission the part belongs to.
    uint32_t definition = node;
    for (int i = 0; i < 16 && !ApIsMissionDefinition(definition); ++i) {
        uint32_t parent = 0;
        if (!SafeRead32(definition + 0x14, &parent) || parent == 0)
            break;
        definition = parent;
    }
    if (!ApIsMissionDefinition(definition)) {
        Log("AP: \"%s\": could not find the mission it belongs to", name);
        return false;
    }

    uint32_t instance = 0, mission_system = 0;
    if (!SafeRead32(definition + 0x104, &instance) || instance == 0 || !SafeRead32(instance + 0x20, &mission_system) || mission_system == 0) {
        Log("AP: \"%s\": its mission has no running copy right now (not in a game?)", name);
        return false;
    }

    const uint32_t arguments[4] = { mission_system, instance, 0, 0 };
    uint32_t result = 0;
    if (!CallOnMainThread(g_exe_start + kRunChildrenFunction, node, 0, arguments, 4, &result))
        return false;

    if (!quiet)
        Log("AP: ran script part \"%s\"", name);
    return true;
}

// Notes where every part of a mission is by walking its tree, so the parts need no memory search of their own.
static void ApIndexTree(uint32_t node, int depth) {
    for (int guard = 0; node != 0 && guard < 400; ++guard) {
        uint32_t vtable = 0, first_child = 0, next = 0, name_length = 0;
        char name[40];
        if (!SafeRead32(node, &vtable) || !IsInExe(vtable))
            return;
        if (SafeRead32(node + 0x3C, &name_length) && name_length >= 4 && name_length < 32 && ReadTextAt(node + 0x1C, name, sizeof(name))
            && strlen(name) == name_length) {
            g_ap_nodes[name] = node;
            g_ap_missing_nodes.erase(name);
        }
        if (depth < 4 && SafeRead32(node + 0x0C, &first_child) && first_child != 0)
            ApIndexTree(first_child, depth + 1);
        if (!SafeRead32(node + 0x10, &next))
            return;
        node = next;
    }
}

static void ApSendLine(const std::string& line);
static void ApToast(const std::string& title, const std::string& text, int style = kToastNormal);
static void ApStateSet(const std::string& key, long long value);
static bool g_ap_option_gifts = true;
static bool g_ap_option_posters = true;

// Collectible gates (1.1), by the kinds the unlock items name: 1 Katey's gifts, 2 movie posters, 3 Zombrex posters.
// g_ap_gated: this seed has that gate. g_ap_gate_in: the gate item has arrived (from the items list, every tick).
static bool g_ap_gated[4];
static bool g_ap_gate_in[4];
static volatile LONG g_ap_warp_wanted = -1;   // the client's /warp: the place asked for (-1 none), done next tick
static DWORD g_ap_warp_asked_at;              // when it was asked for

// Area keys (an option, 1.1): which keys have arrived (bits by kApAreaKeys index, from the items list every tick).
static bool g_ap_option_area_keys = false;
static unsigned g_ap_keys_in;

// The areas Chuck can reach from the safe house with the keys in hand (bits by kApAreas index).
static unsigned ApOpenAreas(unsigned keys) {
    const int count = static_cast<int>(sizeof(kApAreas) / sizeof(kApAreas[0]));
    unsigned reached = 1u << kApStartArea;
    for (bool grew = true; grew;) {
        grew = false;
        for (const auto& link : kApAreaLinks) {
            for (int side = 0; side < 2; ++side) {
                const int from = side ? link.b : link.a, to = side ? link.a : link.b;
                if (!(reached & (1u << from)) || (reached & (1u << to)) || to >= count)
                    continue;
                if (kApAreas[to].key >= 0 && !(keys & (1u << kApAreas[to].key)))
                    continue;
                if (kApAreas[to].needs & ~keys)   // keys it needs beside its own (South Plaza: all of Case 1's)
                    continue;
                reached |= 1u << to;
                grew = true;
            }
        }
    }
    return reached;
}

// What Case <number> still waits for among the area keys: "" when nothing (or no Area Keys option), else the first
// missing key of an area it uses, or a plain description when its keys are in but the way there is still locked.
static std::string ApCaseKeyWanted(int number) {
    if (!g_ap_option_area_keys)
        return "";
    for (const auto& entry : kApCaseAreas) {
        if (entry.number != number)
            continue;
        const unsigned blocked = entry.areas & ~ApOpenAreas(g_ap_keys_in);
        if (!blocked)
            return "";
        for (int i = 0; i < 32; ++i)
            if ((blocked & (1u << i)) && kApAreas[i].key >= 0 && !(g_ap_keys_in & (1u << kApAreas[i].key)))
                return kApAreaKeys[kApAreas[i].key].item;
        return "a key that opens the way";
    }
    return "";
}

// Everything the held case waits for, for the message: "Progressive Case Gate, Underground Key". The message box has
// room for three; more are counted.
static std::string ApCaseWaitsFor(int number, bool gate_missing) {
    std::vector<std::string> wanted;
    if (gate_missing)
        wanted.push_back("Progressive Case Gate");
    for (const auto& entry : kApCaseAreas) {
        if (entry.number != number || !g_ap_option_area_keys)
            continue;
        const unsigned blocked = entry.areas & ~ApOpenAreas(g_ap_keys_in);
        for (int i = 0; i < 32; ++i)
            if ((blocked & (1u << i)) && kApAreas[i].key >= 0 && !(g_ap_keys_in & (1u << kApAreas[i].key)))
                wanted.push_back(kApAreaKeys[kApAreas[i].key].item);
    }
    if (wanted.empty())
        wanted.push_back(ApCaseKeyWanted(number));   // its own keys are in, but not one on the way there
    std::string text;
    for (size_t i = 0; i < wanted.size() && i < 3; ++i)
        text += (i != 0 ? ", " : "") + wanted[i];
    if (wanted.size() > 3)
        text += " and " + std::to_string(wanted.size() - 3) + " more";
    return text;
}

static void ApSetCollectibleGates(const std::string& value) {
    bool gated[4] = {};
    gated[1] = value.find("gift") != std::string::npos;
    gated[2] = value.find("poster") != std::string::npos;
    gated[3] = value.find("spray") != std::string::npos;
    if (memcmp(gated, g_ap_gated, sizeof(gated)) != 0)
        Log("AP: collectible gates: gifts %d, movie posters %d, Zombrex posters %d", gated[1], gated[2], gated[3]);
    memcpy(g_ap_gated, gated, sizeof(gated));
}

// Movie posters: each has a timer in the mod's mission that goes off once when the game reports the
// poster examined. A timer keeps count at +0x50.
static void ApCheckCounters() {
    for (const ApCounterCheck& check : kApCounterChecks) {
        const auto known = g_ap_nodes.find(check.counter);
        uint32_t count = 0;
        if (known == g_ap_nodes.end() || !SafeRead32(known->second + 0x50, &count) || count == 0 || count > 1000)
            continue;
        ApStateSet(std::string("used_") + check.counter, 1);   // for the Movie Poster Gate: never switched back on
        if (g_ap_option_posters)
            ApSendLine(check.location);
    }
}

// True while the game is in live play: the mod's own mission is running. While a save loads the game
// resets every mission to "not started" first, so this is false at the main menu and through loading,
// and it has to stay true for three seconds before anything is delivered.
static DWORD g_ap_live_since;

static bool ApGameIsLive() {
    bool running = false;
    const uint32_t bridge = ApFindScriptNode("AP_Bridge");
    uint32_t instance = 0, state = 0;
    if (bridge != 0 && ApIsMissionDefinition(bridge) && SafeRead32(bridge + 0x104, &instance) && instance != 0
        && SafeRead32(instance + 0x08, &state) && state == 1)
        running = true;

    const DWORD now = GetTickCount();
    if (!running) {
        g_ap_live_since = 0;
        return false;
    }
    if (g_ap_live_since == 0) {
        g_ap_live_since = now != 0 ? now : 1;

        // The game rebuilds its missions when a save loads, so every part has moved: find them all again.
        g_ap_nodes.clear();
        g_ap_nodes["AP_Bridge"] = bridge;
        uint32_t first_child = 0;
        if (SafeRead32(bridge + 0x0C, &first_child))
            ApIndexTree(first_child, 0);
        Log("AP: %u script part(s) indexed", static_cast<unsigned int>(g_ap_nodes.size()));
    }
    return now - g_ap_live_since >= 3000;
}

// Research: every mission the game has loaded, with what is known about its state.
static void ApListMissions() {
    const uint32_t vtable = static_cast<uint32_t>(g_exe_start + kMissionDefinitionVtable);
    ScanAll(vtable, vtable);

    std::vector<uint32_t> definitions;
    for (size_t i = 0; i < g_result_count; ++i)
        definitions.push_back(static_cast<uint32_t>(g_results[i]));

    Log("%u mission definition(s)", static_cast<unsigned int>(definitions.size()));
    for (const uint32_t definition : definitions) {
        char name[40] = "?";
        ReadTextAt(definition + 0x1C, name, sizeof(name));

        uint32_t start = 0, duration = 0, instance = 0, flags = 0, more = 0;
        SafeRead32(definition + 0x44, &start);
        SafeRead32(definition + 0x48, &duration);
        SafeRead32(definition + 0x104, &instance);
        SafeRead32(definition + 0x108, &flags);
        SafeRead32(definition + 0x10C, &more);

        uint32_t words[8] = {};
        if (instance != 0) {
            for (int i = 0; i < 8; ++i)
                SafeRead32(instance + 4 + i * 4, &words[i]);
        }

        Log("  0x%08X %-32s start %6u dur %7u flags %08X %08X inst %08X: %X %X %X %X %X %X %X %X", definition, name, start, duration,
            flags, more, instance, words[0], words[1], words[2], words[3], words[4], words[5], words[6], words[7]);
    }
}

// Research that runs by itself while the game is played: whenever a mission starts, ends or changes its
// result, one line goes to the log. This is how the meaning of the state values gets worked out.
//   instance + 0x04 = game time it started, + 0x08 = state (0 not started, 1 running, 2 finished),
//   + 0x10 and + 0x18 = not understood yet (they differ between missions that ended differently)
struct ApWatchedMission {
    uint32_t definition;
    uint32_t values[4];
};

static std::vector<ApWatchedMission> g_ap_watched_missions;
static std::map<std::string, uint32_t> g_ap_mission_by_name;   // rebuilt with the list above
static bool g_ap_mission_watch = true;

static bool ApReadMissionValues(uint32_t definition, uint32_t* values) {
    uint32_t instance = 0;
    if (!ApIsMissionDefinition(definition) || !SafeRead32(definition + 0x104, &instance) || instance == 0)
        return false;
    // A state above 3 means this is not a live mission (a leftover copy in freed memory); leave it alone.
    return SafeRead32(instance + 0x04, &values[0]) && SafeRead32(instance + 0x08, &values[1]) && values[1] <= 3
        && SafeRead32(instance + 0x10, &values[2]) && SafeRead32(instance + 0x18, &values[3]);
}

static bool g_ap_option_psychopaths = true;
static void ApFactsFinished(const char* reason);

// A mission's state: 0 not started, 1 running, 2 finished, 3 failed or expired. Cases and psychopaths are
// checks when their mission reaches 2. This also catches up on anything finished while the client was off.
static void ApCheckMissionState(const char* mission_name, uint32_t state, bool changed) {
    for (const ApMissionCheck& check : kApMissionChecks) {
        if (strcmp(check.mission, mission_name) != 0)
            continue;
        if (state == 2 && (check.kind != 2 || g_ap_option_psychopaths))
            ApSendLine(check.location);
        else if (state == 3 && changed && check.kind == 1)
            ApToast("Archipelago", std::string(check.location) + " was failed. Load a save to continue the story.");
        return;
    }
    if (state == 2 && strcmp(mission_name, kApTheFactsMission) == 0)
        ApFactsFinished("its mission is finished");
    else if (state == 2 && strcmp(mission_name, kApOvertimeMission) == 0)
        ApSendLine("GOAL: Overtime");
}

// A mission's state by its name (0 not started, 1 running, 2 finished, 3 failed or expired), or -1 if unknown.
static int ApMissionState(const char* name) {
    const auto found = g_ap_mission_by_name.find(name);
    uint32_t values[4];
    if (found == g_ap_mission_by_name.end() || !ApReadMissionValues(found->second, values))
        return -1;
    return static_cast<int>(values[1]);
}

static void ApWatchMissions() {

    // (Re)build the list when it is empty or the game has thrown its missions away.
    if (g_ap_watched_missions.empty() || !ApIsMissionDefinition(g_ap_watched_missions[0].definition)) {
        g_ap_watched_missions.clear();
        g_ap_mission_by_name.clear();
        const uint32_t vtable = static_cast<uint32_t>(g_exe_start + kMissionDefinitionVtable);
        ScanAll(vtable, vtable);
        for (size_t i = 0; i < g_result_count && i < 600; ++i) {
            ApWatchedMission mission = {};
            mission.definition = static_cast<uint32_t>(g_results[i]);
            if (ApReadMissionValues(mission.definition, mission.values)) {
                g_ap_watched_missions.push_back(mission);

                char name[40] = "?";
                ReadTextAt(mission.definition + 0x1C, name, sizeof(name));
                g_ap_mission_by_name[name] = mission.definition;
                ApCheckMissionState(name, mission.values[1], false);
            }
        }
        Log("AP: watching %u mission(s) for changes", static_cast<unsigned int>(g_ap_watched_missions.size()));
        return;
    }

    for (ApWatchedMission& mission : g_ap_watched_missions) {
        uint32_t now[4];
        if (!ApReadMissionValues(mission.definition, now) || memcmp(now, mission.values, sizeof(now)) == 0)
            continue;

        char name[40] = "?";
        ReadTextAt(mission.definition + 0x1C, name, sizeof(name));
        if (g_ap_mission_watch)
            Log("MISSION %s: state %u -> %u, started %u -> %u, a %u -> %u, b %u -> %u", name, mission.values[1], now[1],
                mission.values[0], now[0], mission.values[2], now[2], mission.values[3], now[3]);
        if (now[1] != mission.values[1])
            ApCheckMissionState(name, now[1], true);
        memcpy(mission.values, now, sizeof(now));
    }
}

// ---------------------------------------------------------------- state for the current multiworld

static bool g_ap_active;                 // The client is alive and a seed is known.
static std::vector<std::string> g_ap_sendcheck_waiting;   // /sendcheck lines that came before the seed was known
static bool g_ap_was_live;               // The game was in live play at the last look (not a menu, not loading).
static DWORD g_ap_hold_until;            // Test aid: treat the items file as fresh until this tick ("aphold").
static bool g_ap_in_play;                // The game has shown signs of being played since the plugin started.
static std::string g_ap_seed;            // Cleaned seed name (also the folder name).
static std::wstring g_ap_seed_dir;       // "<game>\dr2_ap_seeds\<seed>\"
static std::set<std::string> g_ap_sent;  // Every line already in the outbox.
static std::vector<std::string> g_ap_unwritten;   // Lines the outbox would not take (file busy); tried again every tick.
static std::map<std::string, long long> g_ap_state;

static int g_ap_option_kills = 10;
static int g_ap_option_levels = 20;
static int g_ap_option_zombrex = 4;
static bool g_ap_option_survivors = true;


static DWORD g_ap_last_death_tick;
static DWORD g_ap_ignore_death_until;
static bool g_ap_deathlink_pending;
static std::string g_ap_deathlink_text;
static uint32_t g_ap_last_kills;
static bool g_ap_kills_known;
static int g_ap_regive_count;

static const uintptr_t kGiveKeyItemFunction = 0x442CD0;  // 0x00842CD0: this = stats; (item id, 0)
static const uintptr_t kStatsLevel = 0x20;
static const uintptr_t kStatsHealth = 0x2C;

static std::wstring ApWide(const std::string& text) {
    wchar_t buffer[512];
    if (MultiByteToWideChar(CP_UTF8, 0, text.c_str(), -1, buffer, 512) == 0)
        return L"";
    return buffer;
}

static void ApToast(const std::string& title, const std::string& text, int style) {
    QueueToast(ApWide(title).c_str(), ApWide(text).c_str(), style);
}

static bool ApReadWholeFile(const std::wstring& path, std::string& contents) {
    contents.clear();
    const HANDLE file = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE)
        return false;

    char chunk[4096];
    DWORD bytes_read = 0;
    while (ReadFile(file, chunk, sizeof(chunk), &bytes_read, nullptr) && bytes_read != 0)
        contents.append(chunk, bytes_read);
    CloseHandle(file);
    return true;
}

static bool ApWriteWholeFile(const std::wstring& path, const std::string& contents, bool append) {
    // _wfsopen with _SH_DENYNO: _wfopen_s opens a file for writing with no sharing, so the open fails whenever the
    // client (or a virus scanner) is reading the file at that moment.
    FILE* const file = _wfsopen(path.c_str(), append ? L"ab" : L"wb", _SH_DENYNO);
    if (file == nullptr)
        return false;
    const bool whole = fwrite(contents.data(), 1, contents.size(), file) == contents.size();
    return fclose(file) == 0 && whole;
}

static std::vector<std::string> ApSplitLines(const std::string& contents) {
    std::vector<std::string> lines;
    size_t start = 0;
    while (start < contents.size()) {
        size_t end = contents.find('\n', start);
        if (end == std::string::npos)
            end = contents.size();

        std::string line = contents.substr(start, end - start);
        while (!line.empty() && (line.back() == '\r' || line.back() == ' '))
            line.pop_back();
        if (!line.empty())
            lines.push_back(line);

        start = end + 1;
    }
    return lines;
}

static long long ApStateGet(const std::string& key) {
    const auto found = g_ap_state.find(key);
    return found == g_ap_state.end() ? 0 : found->second;
}

static void ApStateSet(const std::string& key, long long value) {
    if (g_ap_seed.empty())
        return;
    const auto found = g_ap_state.find(key);
    if (found != g_ap_state.end() && found->second == value)
        return;

    g_ap_state[key] = value;

    std::string contents;
    for (const auto& entry : g_ap_state)
        contents += entry.first + " " + std::to_string(entry.second) + "\r\n";
    // Written beside the real file and swapped in, so a crash or power cut mid-write never leaves it half written
    // (the count of items handed out lives here).
    const std::wstring path = g_ap_seed_dir + L"dr2_ap_state.txt", fresh = g_ap_seed_dir + L"dr2_ap_state.tmp";
    if (!ApWriteWholeFile(fresh, contents, false) || !MoveFileExW(fresh.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING))
        ApWriteWholeFile(path, contents, false);
}

// Same rule as the client's clean_seed(): letters, digits, '-' and '_' stay, everything else becomes '_'.
static std::string ApCleanSeed(const std::string& seed) {
    std::string clean;
    for (const char c : seed) {
        const bool keep = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '-' || c == '_';
        clean += keep ? c : '_';
    }
    return clean;
}

// Switches to the given multiworld's folder and loads what was saved there.
static void ApUseSeed(const std::string& seed) {
    const std::string clean = ApCleanSeed(seed);
    if (clean.empty() || clean == g_ap_seed)
        return;

    g_ap_seed = clean;
    const std::wstring seeds_dir = PathInGameDir(L"dr2_ap_seeds");
    CreateDirectoryW(seeds_dir.c_str(), nullptr);
    g_ap_seed_dir = seeds_dir + L"\\" + ApWide(clean) + L"\\";
    CreateDirectoryW(g_ap_seed_dir.c_str(), nullptr);

    g_ap_sent.clear();
    g_ap_unwritten.clear();
    g_ap_state.clear();

    std::string contents;
    if (ApReadWholeFile(g_ap_seed_dir + L"dr2_ap_outbox.txt", contents)) {
        for (const std::string& line : ApSplitLines(contents))
            g_ap_sent.insert(line);
    }
    if (ApReadWholeFile(g_ap_seed_dir + L"dr2_ap_state.txt", contents)) {
        for (const std::string& line : ApSplitLines(contents)) {
            const size_t space = line.find(' ');
            if (space != std::string::npos)
                g_ap_state[line.substr(0, space)] = _strtoi64(line.c_str() + space + 1, nullptr, 10);
        }
    }

    Log("AP: multiworld %s (%u check(s) already found, %d item(s) already handed out)", clean.c_str(),
        static_cast<unsigned int>(g_ap_sent.size()), static_cast<int>(ApStateGet("ap_index")));
}

// Writes a line to the outbox once. Used for locations and for "GOAL: ..." lines.
static void ApSendLine(const std::string& line) {
    if (g_ap_seed.empty()) {
        Log("AP: \"%s\" not recorded: no multiworld is linked", line.c_str());
        return;
    }
    if (g_ap_sent.count(line) != 0)
        return;

    g_ap_sent.insert(line);
    if (ApWriteWholeFile(g_ap_seed_dir + L"dr2_ap_outbox.txt", line + "\r\n", true))
        Log("AP: CHECK %s", line.c_str());
    else {
        Log("AP: could not write \"%s\" to the outbox yet; it will be tried again", line.c_str());
        g_ap_unwritten.push_back(line);
    }
}

// Lines the outbox would not take when they were found: in order, until one fails again.
static void ApRetryOutbox() {
    while (!g_ap_unwritten.empty()) {
        if (!ApWriteWholeFile(g_ap_seed_dir + L"dr2_ap_outbox.txt", g_ap_unwritten.front() + "\r\n", true))
            return;
        Log("AP: CHECK %s (written late)", g_ap_unwritten.front().c_str());
        g_ap_unwritten.erase(g_ap_unwritten.begin());
    }
}

// ---------------------------------------------------------------- checks

static void ApFactsFinished(const char* reason) {
    Log("AP: The Facts finished (%s)", reason);
    ApSendLine(kApTheFactsLocation);
    ApSendLine("GOAL: The Facts");
}

static void ApOnSurvivor(int status, const char* internal_name) {
    // Some survivors exist in several outfits: "srv_jack_0", "srv_jack_3". They are one person.
    std::string base = internal_name;
    const size_t underscore = base.rfind('_');
    if (underscore != std::string::npos && underscore > 4 && underscore + 1 < base.size()) {
        bool digits = true;
        for (size_t i = underscore + 1; i < base.size(); ++i)
            digits = digits && base[i] >= '0' && base[i] <= '9';
        if (digits)
            base.erase(underscore);
    }

    if (status == 0 || status == 2)
        Log("AP: survivor %s %s", internal_name, status == 2 ? "rescued" : "joined");
    else
        Log("AP: survivor %s status %d (meaning not known yet)", internal_name, status);
    if (status != 2 || !g_ap_option_survivors)
        return;

    for (const ApSurvivor& survivor : kApSurvivors) {
        if (base == survivor.internal_name) {
            ApSendLine(survivor.location);
            return;
        }
    }
    Log("AP: %s is not a survivor with a check", base.c_str());
}

static int g_ap_option_sprays = 0;

// The game clock gains [exe + 0x950D00] seconds once every real second: 12 as shipped. Writing it sets the
// clock's speed (measured 2026-11-16: 0 stops it, 6 is half speed). It is only ever written when it holds
// one of the values this plugin knows, so a different build of the game is left alone.
static const uintptr_t kClockRateOffset = 0x950D00;   // 0x00D50D00
static const uint32_t kClockRateNormal = 12, kClockRateSlowed = 6;
static uint32_t g_ap_option_clock_rate = kClockRateNormal;

static bool g_ap_clock_stopped_by_us;   // a speed of 0 is only ever changed back when this plugin set it

static void ApSetClockRate(uint32_t rate) {
    uint32_t now = 0;
    if (!SafeRead32(g_exe_start + kClockRateOffset, &now) || now == rate)
        return;
    if (now != kClockRateNormal && now != kClockRateSlowed && !(now == 0 && g_ap_clock_stopped_by_us)) {
        // Someone else set it (a test, another tool). Say so once per value, not twice a second.
        static uint32_t last_unknown = kClockRateNormal;
        if (now != last_unknown) {
            last_unknown = now;
            Log("AP: the clock's speed reads %u, which is not a value this plugin knows; left alone", now);
        }
        return;
    }
    SafeWrite32(g_exe_start + kClockRateOffset, rate);
    g_ap_clock_stopped_by_us = rate == 0;
    Log("AP: clock speed set to %u (normal is %u)", rate, kClockRateNormal);
}

// Case gates. With the "case_gates" option on, a case does not begin until its gate item has arrived: when the
// clock comes within kApGateMargin of the case's start (kApCaseStarts in Tables.h) and "gate_<case>" is not yet
// in the state file, the clock is stopped, and started again when the item comes.
// The clock itself (it starts with 0x00C3D688) keeps days at +0x14, hours +0x18, minutes +0x1C, seconds +0x20.
static const uintptr_t kClockVtableOffset = 0x83D688;   // 0x00C3D688
static const long long kApGateMargin = 120;             // clock seconds: ten real seconds at normal speed
static bool g_ap_option_case_gates = false;
static uint32_t g_ap_clock;
static DWORD g_ap_last_clock_search;
static int g_ap_held_case;                              // the case the clock is being held for, or 0
static DWORD g_ap_story_due_since;                      // since when the earliest unfinished case has been at its end
static const uint32_t kApCase7Start = 291601;           // Case 7-1's own start in the game's data
static const uint32_t kApCase7Parked = 590000;          // where it waits without its gate item: past the end of the game

static bool ApReadClock(uint32_t clock, long long* seconds) {
    uint32_t vtable = 0, days = 0, hours = 0, minutes = 0, secs = 0;
    if (clock < 0x10000 || !SafeRead32(clock, &vtable) || vtable != g_exe_start + kClockVtableOffset ||
        !SafeRead32(clock + 0x14, &days) || !SafeRead32(clock + 0x18, &hours) ||
        !SafeRead32(clock + 0x1C, &minutes) || !SafeRead32(clock + 0x20, &secs))
        return false;
    if (days > 30 || hours > 23 || minutes > 59 || secs > 59)
        return false;
    *seconds = ((days * 24LL + hours) * 60 + minutes) * 60 + secs;
    return true;
}

// The time on the game's clock in seconds, or -1 when the clock cannot be found (looked for every five seconds).
static long long ApClockSeconds(DWORD now) {
    long long seconds = 0;
    if (ApReadClock(g_ap_clock, &seconds))
        return seconds;
    g_ap_clock = 0;
    if (g_ap_last_clock_search != 0 && now - g_ap_last_clock_search < 5000)
        return -1;
    g_ap_last_clock_search = now;
    const uint32_t vtable = static_cast<uint32_t>(g_exe_start + kClockVtableOffset);
    ScanAll(vtable, vtable);
    for (size_t i = 0; i < g_result_count && i < 64; ++i) {
        if (ApReadClock(static_cast<uint32_t>(g_results[i]), &seconds)) {
            g_ap_clock = static_cast<uint32_t>(g_results[i]);
            Log("AP: the game's clock found at 0x%08X", g_ap_clock);
            return seconds;
        }
    }
    return -1;
}

// Full timers (2026-11-17, the wanted version). A mission's bar in the Messages list is drawn from its definition:
// + 0x44 = StartTime and + 0x48 = Duration, both in clock seconds (shown in game on Case 1-4: moving StartTime
// from 25200 to 54300 refilled its nearly empty bar). So once a second every running mission has its StartTime
// set to the clock's "now", which keeps its bar full for as long as it runs while the clock itself goes on.
// Survivors can still die. Left alone: missions not running, missions with no length, and the Zombrex ones
// (Katey's dose is a time of day, not a countdown).
// "cases_never_expire" covers the cases, The Facts and Overtime; "survivors_never_expire" covers the rest
// (survivor and psychopath missions). Both off unless the client asks.
static bool g_ap_option_cases_full = false;
static bool g_ap_option_survivors_full = false;
static const uintptr_t kMissionInstanceEnd = 0x2C;
static const uintptr_t kMissionType = 0x88;
static const uintptr_t kMissionDisplayName = 0x40, kMissionStartTime = 0x44, kMissionDuration = 0x48;

static bool ApIsCaseMission(const char* name) {
    return strncmp(name, "Case", 4) == 0 || strcmp(name, kApTheFactsMission) == 0 || strcmp(name, kApOvertimeMission) == 0;
}

// Whether full timers apply to this mission definition, and its length. Only missions the player is shown: their
// DisplayName (+ 0x40) is a mission text, 80000 and up. The game also runs its own housekeeping as missions
// (Day1, LootersSpawn, CountDown...); those have no such name and must keep their real times (seen in game on
// 1.26, which wrongly held them too).
static bool ApTimerCovered(uint32_t definition, uint32_t* start, uint32_t* duration, char* name, size_t name_size) {
    uint32_t display = 0;
    if (!ApIsMissionDefinition(definition) || !SafeRead32(definition + kMissionStartTime, start)
        || !SafeRead32(definition + kMissionDuration, duration) || !SafeRead32(definition + kMissionDisplayName, &display))
        return false;
    if (*duration == 0 || *duration > 600000 || *start > 600000 || display < 80000 || display >= 90000)
        return false;
    snprintf(name, name_size, "?");
    ReadTextAt(definition + 0x1C, name, name_size);
    if (strstr(name, "Zombrex") != nullptr)
        return false;
    return ApIsCaseMission(name) ? g_ap_option_cases_full : g_ap_option_survivors_full;
}

static void ApKeepTimersFull(DWORD now) {
    if (!g_ap_option_cases_full && !g_ap_option_survivors_full)
        return;
    const long long seconds = ApClockSeconds(now);
    if (seconds <= 0 || seconds > 600000)
        return;
    for (const ApWatchedMission& mission : g_ap_watched_missions) {
        uint32_t values[4], start = 0, duration = 0;
        char name[40];
        if (!ApReadMissionValues(mission.definition, values) || values[1] > 1)
            continue;
        if (!ApTimerCovered(mission.definition, &start, &duration, name, sizeof(name)) || static_cast<long long>(start) >= seconds)
            continue;
        if (values[1] == 0) {
            // Only cases (1, 2, 14), case preludes (12), survivors (3) and psychopaths (4): never a fail handler
            // (8), which would otherwise be held open too (seen 2026-11-24 with Case2-2FailChase and its kin).
            uint32_t type = 0;
            if (!SafeRead32(mission.definition + kMissionType, &type)
                || !(type == 1 || type == 2 || type == 3 || type == 4 || type == 12 || type == 14))
                continue;
            // Not started yet, but its time has begun: it is waiting for the mission before it (or for a free
            // place in the list). The game fails such a mission the moment its turn comes if its time is already
            // over (seen 2026-11-18: Case 1-2 was finished at 18:35, and Case 1-3, whose time ran 07:00 to 17:00,
            // went straight to failed). So its time is kept open, with at least one game hour always left.
            // (A mission shorter than two hours keeps half its length: the start must stay behind the clock, or
            // the mission would never begin.)
            const long long kept_open = duration / 2 < 3600 ? duration / 2 : 3600;
            const long long kept_start = seconds + kept_open - static_cast<long long>(duration);
            if (kept_start > static_cast<long long>(start)) {
                static std::set<uint32_t> told_waiting;
                if (told_waiting.insert(mission.definition).second)
                    Log("AP: keeping the time of %s open until it starts (start was %u, length %u)", name, start, duration);
                SafeWrite32(mission.definition + kMissionStartTime, static_cast<uint32_t>(kept_start));
                // The running copy too, where there is one: the game goes by its times (seen 2026-12-19: with only the
                // definition moved, Case 2-1 went straight to failed after a film had moved the clock past its end).
                uint32_t copy = 0, copy_owner = 0;
                if (SafeRead32(mission.definition + 0x104, &copy) && copy != 0 && SafeRead32(copy + 0x1C, &copy_owner)
                    && copy_owner == mission.definition) {
                    SafeWrite32(copy + 0x28, static_cast<uint32_t>(kept_start));
                    SafeWrite32(copy + kMissionInstanceEnd, static_cast<uint32_t>(kept_start) + duration);
                }
            }
            continue;
        }
        static std::set<uint32_t> told;
        if (told.insert(mission.definition).second)
            Log("AP: keeping the timer of %s full (start was %u, length %u)", name, start, duration);
        SafeWrite32(mission.definition + kMissionStartTime, static_cast<uint32_t>(seconds));
        // The bar is drawn from the definition, but the game fails a mission from the running copy's own end
        // time: instance + 0x1C = its definition, + 0x28 = start, + 0x2C = end (seen in game on Case 1-4: with only
        // the definition moved it failed at its real 17:00; with + 0x2C moved it lived on). Keep the end a full
        // length ahead of the clock. Only ever moved later.
        uint32_t instance = 0, owner = 0, end = 0;
        const uint32_t wanted_end = static_cast<uint32_t>(seconds) + duration;
        if (SafeRead32(mission.definition + 0x104, &instance) && instance != 0 && SafeRead32(instance + 0x1C, &owner)
            && owner == mission.definition && SafeRead32(instance + kMissionInstanceEnd, &end) && end != 0 && end < wanted_end)
            SafeWrite32(instance + kMissionInstanceEnd, wanted_end);
    }
}

// Keeping the times ahead once a second is not enough: on a load the game puts every mission's times back to the
// originals and at once fails whatever is past its real end, before this plugin gets a turn (seen in game on
// 1.28: Welcome to the Family, kept alive past its 19:00, was failed by the next load). So the failing itself is
// stopped. The game fails a mission through an event; its handler at 0x004E0CBC reads the mission's running copy
// from [esi + 0x2C], skips everything if that is 0, and otherwise calls the fail routine 0x004CEDB0 (found with
// a write watch on a mission's state and a probe on that routine while a mission ran out).
// The hook sits on that first instruction. If the mission is one full timers cover, is running, and the clock
// has reached its end (so this is a time-out and not a survivor dying or a boss fight lost), the end is moved a
// full length ahead and the event's copy pointer is cleared, which makes the game's own code skip the failure.
static const uintptr_t kFailEventHandler = 0xE0CBC;   // 0x004E0CBC: mov ecx,[esi+0x2C]; test ecx,ecx; jz (skip)
static SafetyHookMid g_ap_expiry_hook;
static bool g_ap_expiry_hook_installed = false;
static long g_ap_expiries_stopped = 0;       // the hook and the report both run on the game's main thread
static uint32_t g_ap_expiry_last_definition = 0;
static long g_ap_expiries_passed = 0;
static uint32_t g_ap_expiry_passed_definition = 0, g_ap_expiry_passed_end = 0;
static long long g_ap_expiry_passed_clock = 0;

static void ApOnFailEvent(SafetyHookContext& context) {
    if (!g_ap_active || (!g_ap_option_cases_full && !g_ap_option_survivors_full))
        return;
    const uint32_t event = static_cast<uint32_t>(context.esi);
    uint32_t instance = 0, state = 0, definition = 0, end = 0, start = 0, duration = 0;
    long long seconds = 0;
    char name[40];
    if (event < 0x10000 || !SafeRead32(event + 0x2C, &instance) || instance < 0x10000)
        return;
    if (!SafeRead32(instance + 0x08, &state) || state != 1 || !SafeRead32(instance + 0x1C, &definition)
        || !SafeRead32(instance + kMissionInstanceEnd, &end) || end == 0)
        return;
    if (!ApTimerCovered(definition, &start, &duration, name, sizeof(name)))
        return;
    // Straight after the game starts the clock has not been looked for yet (that happens once Chuck is in the
    // world), and a load fails overdue missions before then; so look for it here, at most every two seconds.
    if (!ApReadClock(g_ap_clock, &seconds)) {
        static DWORD last_search = 0;
        const DWORD now = GetTickCount();
        seconds = -1;
        if (last_search == 0 || now - last_search >= 2000) {
            last_search = now;
            // A search of its own: this runs on the game's main thread, and the shared result list belongs to the
            // plugin's own thread, which may be in the middle of a search.
            uint32_t found[64];
            const size_t count = ScanAllInto(static_cast<uint32_t>(g_exe_start + kClockVtableOffset), found, 64);
            for (size_t i = 0; i < count && seconds < 0; ++i) {
                long long read = 0;
                if (ApReadClock(found[i], &read)) {
                    g_ap_clock = found[i];
                    seconds = read;
                }
            }
        }
    }
    if (seconds <= 0 || seconds > 600000 || seconds + 12 < static_cast<long long>(end)) {
        // Clock unknown, or the mission still had time: a real failure, leave it to the game. Noted for the log.
        g_ap_expiry_passed_definition = definition;
        g_ap_expiry_passed_clock = seconds;
        g_ap_expiry_passed_end = end;
        ++g_ap_expiries_passed;
        return;
    }
    SafeWrite32(instance + kMissionInstanceEnd, static_cast<uint32_t>(seconds) + duration);
    SafeWrite32(definition + kMissionStartTime, static_cast<uint32_t>(seconds));
    SafeWrite32(event + 0x2C, 0);
    g_ap_expiry_last_definition = definition;
    ++g_ap_expiries_stopped;
}

static void ApInstallExpiryHook() {
    // Only on the game version this was worked out on: the five bytes the hook replaces must be the known ones.
    const uintptr_t address = g_exe_start + kFailEventHandler;
    uint32_t first = 0, second = 0;
    if (!SafeRead32(address, &first) || !SafeRead32(address + 4, &second) || first != 0x852C4E8B || (second & 0xFF) != 0xC9) {
        Log("AP: mission time-out code not as expected at 0x%08X (%08X %08X); full timers will not survive a load",
            static_cast<unsigned int>(address), first, second);
        return;
    }
    g_ap_expiry_hook = safetyhook::create_mid(reinterpret_cast<void*>(address), &ApOnFailEvent);
    g_ap_expiry_hook_installed = true;
    Log("AP: mission time-out watcher installed");
}

static void ApPrintLogOff();   // research hook, further down; removed with the others when the plugin unloads

static void ApRemoveExpiryHook() {
    ApPrintLogOff();
    if (g_ap_expiry_hook_installed)
        g_ap_expiry_hook.reset();
    g_ap_expiry_hook_installed = false;
}

// Says in the log what the hook above stopped (the hook itself stays quiet: it runs inside the game's own code).
static void ApReportExpiries() {
    static long passed_reported = 0;
    if (g_ap_expiries_passed != passed_reported) {
        char passed_name[40] = "?";
        ReadTextAt(g_ap_expiry_passed_definition + 0x1C, passed_name, sizeof(passed_name));
        Log("AP: let %ld failure(s) through; the latest was %s (clock %lld, its end %u)", g_ap_expiries_passed - passed_reported,
            passed_name, g_ap_expiry_passed_clock, g_ap_expiry_passed_end);
        passed_reported = g_ap_expiries_passed;
    }
    static long reported = 0;
    const long stopped = g_ap_expiries_stopped;
    if (stopped == reported)
        return;
    char name[40] = "?";
    ReadTextAt(g_ap_expiry_last_definition + 0x1C, name, sizeof(name));
    Log("AP: stopped %ld time-out(s); the latest was %s", static_cast<long>(stopped - reported), name);
    reported = stopped;
}

// True while the clock has to stand still: for a case whose gate item (or area key) has not arrived, or at the end
// of a case not yet finished. The player is told once each time the reason changes.
// A stopped clock can still be moved: a film at the cinema puts it 62 minutes on in one go (seen 2026-12-19: held at
// 19:28 for Case 2, it went to 20:30 and Case 2-1 failed). So on every frame of the game a jump that would carry the
// clock past the point where it has to stop is cut short there (ApClockFrame, called from Core.cpp's TickHook).
static const long long kApScriptClocks[] = { 32400, 352800, 370800 };   // the cMissionSetClock times in missions.txt
static volatile LONG g_ap_clock_wall = -1;   // where the clock has to stop, in clock seconds; 0 = where it is; -1 = nowhere
static volatile LONG g_ap_clock_cuts = 0, g_ap_clock_cut_from = 0, g_ap_clock_cut_to = 0;   // for the log

// The first point ahead at which the clock has to stop: a case whose gate or keys are missing, or the end of the
// earliest unfinished case. The same rules as ApGateHoldsClock below.
static LONG ApFindClockWall(long long seconds) {
    long long wall = -1;
    const auto at = [&wall](long long point) { if (wall < 0 || point < wall) wall = point; };
    if (g_ap_option_case_gates) {
        if (seconds < kApCaseStarts[0].start && !ApCaseKeyWanted(1).empty())
            at(kApCase1Start - kApGateMargin);
        for (const auto& gate : kApCaseStarts)
            if (ApStateGet("gate_" + std::to_string(gate.number)) == 0 || !ApCaseKeyWanted(gate.number).empty())
                at(gate.start - kApGateMargin);
    }
    if (g_ap_option_cases_full) {
        for (const auto& row : kApCaseEnds) {
            const int state = ApMissionState(row.mission);
            if (state == 2 || (state == 0 && strncmp(row.mission, "Zombrex", 7) == 0))
                continue;
            if (state == 0 || state == 1)
                at(row.end - kApGateMargin);
            break;
        }
    }
    return static_cast<LONG>(wall);
}

// On the game's own thread, every frame: two reads and a comparison unless the clock has just jumped.
static void ApClockFrame() {
    static long long last = -1;
    const LONG wall = g_ap_clock_wall;
    long long seconds = 0;
    if (!g_ap_active || wall < 0 || !ApReadClock(g_ap_clock, &seconds)) {
        last = -1;
        return;
    }
    const long long before = last;
    last = seconds;
    // Only a jump forward of a minute to four hours (a film), never a time the game's own script sets (those are the
    // story's: kApScriptClocks), and never more than back to where the clock was.
    if (before < 0 || seconds - before <= 60 || seconds - before > 4 * 3600 || seconds <= wall + 60)
        return;
    for (const long long set : kApScriptClocks)
        if (seconds >= set && seconds < set + 12)
            return;
    const long long to = before > wall ? before : wall;
    SafeWrite32(g_ap_clock + 0x14, static_cast<uint32_t>(to / 86400));
    SafeWrite32(g_ap_clock + 0x18, static_cast<uint32_t>(to / 3600 % 24));
    SafeWrite32(g_ap_clock + 0x1C, static_cast<uint32_t>(to / 60 % 60));
    SafeWrite32(g_ap_clock + 0x20, static_cast<uint32_t>(to % 60));
    last = to;
    InterlockedExchange(&g_ap_clock_cut_from, static_cast<LONG>(seconds));
    InterlockedExchange(&g_ap_clock_cut_to, static_cast<LONG>(to));
    InterlockedIncrement(&g_ap_clock_cuts);
}

static bool ApGateHoldsClock(DWORD now) {
    int holding = 0;
    long long seconds = -1;
    if (g_ap_option_case_gates || g_ap_option_cases_full) {
        seconds = ApClockSeconds(now);
        if (seconds < 0)
            return g_ap_held_case != 0 || ApStateGet("held_case") != 0;   // cannot read the clock right now: keep things as they are
    }
    if (g_ap_option_case_gates) {
        // Case 1 has no gate item, but with area keys it waits from its start (7:00 on the first day) until it can
        // reach South Plaza, Americana and the streets; those keys are always early in the player's own world.
        if (seconds >= kApCase1Start - kApGateMargin && seconds < kApCaseStarts[0].start && !ApCaseKeyWanted(1).empty())
            holding = 1;
        for (const auto& gate : kApCaseStarts) {
            if (holding != 0)
                break;
            if (seconds >= gate.start - kApGateMargin
                && (ApStateGet("gate_" + std::to_string(gate.number)) == 0 || !ApCaseKeyWanted(gate.number).empty())) {
                holding = gate.number;
                break;
            }
        }
    }
    // Case 7 has no time of its own: it follows Case 6-4 at once (its start in the game's data is one second after
    // Case 6's). So its gate is held by other means, NOT YET SEEN IN GAME: while "Case 7 Missions" has not arrived,
    // Case 7-1's start (definition + 0x44, running copy + 0x28) is kept far in the future, and once Case 6-4 is
    // finished the clock stops, so the rest of the timeline waits too. When the item arrives the start is put back.
    if (g_ap_option_case_gates) {
        const auto case71 = g_ap_mission_by_name.find("Case7-1");
        if (case71 != g_ap_mission_by_name.end()) {
            const bool have = ApStateGet("gate_7") != 0 && ApCaseKeyWanted(7).empty();
            uint32_t values[4] = {}, start = 0, duration = 0, instance = 0, owner = 0;
            char held_name[40] = "";
            if (ReadTextAt(case71->second + 0x1C, held_name, sizeof(held_name)) && strcmp(held_name, "Case7-1") == 0
                && ApReadMissionValues(case71->second, values) && values[1] == 0
                && SafeRead32(case71->second + kMissionStartTime, &start) && SafeRead32(case71->second + kMissionDuration, &duration)) {
                const uint32_t wanted = have ? kApCase7Start : kApCase7Parked;
                if ((have && start == kApCase7Parked) || (!have && start != kApCase7Parked)) {
                    SafeWrite32(case71->second + kMissionStartTime, wanted);
                    if (SafeRead32(case71->second + 0x104, &instance) && instance != 0 && SafeRead32(instance + 0x1C, &owner)
                        && owner == case71->second) {
                        SafeWrite32(instance + 0x28, wanted);
                        SafeWrite32(instance + kMissionInstanceEnd, wanted + duration);
                    }
                    Log(have ? "AP: Case 7-1 may begin (its start is back at %u)" : "AP: Case 7-1 held back until its gate item arrives (start moved to %u)", wanted);
                }
            }
            if (!have && holding == 0 && ApMissionState("Case6-4") == 2)
                holding = 7;
        }
    }
    // What the held case waits for: its gate item first, then any area key it needs.
    static std::string s_told;
    std::string told;
    if (holding != 0) {
        const bool gate = holding != 1 && (ApStateGet("gate_" + std::to_string(holding)) == 0 || ApCaseKeyWanted(holding).empty());
        told = "Case " + std::to_string(holding) + " waits for " + ApCaseWaitsFor(holding, gate);
    }

    // The clock also waits for the story (Data.py, CASE_ENDS): it stops just before the end of the earliest case not
    // yet finished, so neither the case nor the helper missions its set pieces hang on (many of them unnamed, which
    // full timers cannot keep) ever time out. Finishing the case lets it run again. NOT YET SEEN IN GAME.
    bool waits_for_story = false, due = false;
    if (holding == 0 && g_ap_option_cases_full) {
        for (const auto& row : kApCaseEnds) {
            const int state = ApMissionState(row.mission);
            if (state == 2)
                continue;                                               // finished: on to the next one
            const bool dose = strncmp(row.mission, "Zombrex", 7) == 0;  // Katey's dose only counts in its own hour
            if (dose && state == 0 && seconds < row.end - 3600)
                continue;
            if ((state == 1 || (state == 0 && !dose)) && seconds >= row.end - kApGateMargin) {
                // A case's own ending can put the clock at its end a moment before the game marks it finished, so a new
                // hold waits a moment. One that was on already (before a load, or when the game was last closed) does not.
                due = true;
                if (g_ap_story_due_since == 0)
                    g_ap_story_due_since = now != 0 ? now : 1;
                if (now - g_ap_story_due_since >= 1500 || ApStateGet("held_case") == row.number) {
                    holding = row.number;
                    waits_for_story = true;
                    told = std::string("The clock waits until you ") + row.label;
                }
            }
            break;   // a failed or unknown one too: then the story is not the clock's to wait for
        }
    }
    if (!due)
        g_ap_story_due_since = 0;
    // (Told only once it has lasted: an ending scene can sit at its case's end for a while.)
    const bool tell = holding != 0 && (!waits_for_story || now - g_ap_story_due_since >= 20000);

    if (holding != g_ap_held_case) {
        if (holding != 0)
            Log("AP: clock held (Case %d): %s", holding, told.c_str());
        else
            Log("AP: clock running again (it was held for Case %d)", g_ap_held_case);
        g_ap_held_case = holding;
        s_told.clear();
    }
    if (tell && told != s_told) {
        s_told = told;
        ApToast("Time stopped", told, kToastCaseGate);
    }
    // Kept in the state file too: the clock then stands still from the moment the game is next started (ApTick).
    if (holding != ApStateGet("held_case"))
        ApStateSet("held_case", holding);
    InterlockedExchange(&g_ap_clock_wall, holding != 0 ? 0 : seconds >= 0 ? ApFindClockWall(seconds) : -1);
    static LONG s_cuts_told = 0;
    if (g_ap_clock_cuts != s_cuts_told) {
        s_cuts_told = g_ap_clock_cuts;
        Log("AP: the clock jumped to %ld; put back to %ld, where it has to wait", g_ap_clock_cut_from, g_ap_clock_cut_to);
        if (holding != 0)
            s_told.clear();   // say again what the clock waits for
    }
    return holding != 0;
}

// The second clock (asked for 2026-11-17; built on what full timers found, NOT YET SEEN IN GAME).
// While the real clock stands still at a case gate, the player would have nothing new to do. So the plugin
// runs a clock of its own from the moment of the hold, at the speed the game's clock would have had, through
// the band of time that belongs to the held case: from that case's start to the next case's start, and never
// past it. Every survivor or psychopath mission whose own start time falls in the part of the band this clock
// has covered is opened: its start (definition + 0x44 and the running copy's + 0x28) is put just behind the
// real clock, and its end a full length ahead, so the game sees a mission that is due now.
// Cases themselves are never opened this way; that is what the gate item is for. Nothing is opened twice: the
// game does not restart a mission that has run, and a mission moved behind the real clock is out of the band.
// The clock's reading is kept in the multiworld's state ("band_clock_<case>") so a load or restart carries on.
static bool g_ap_option_second_clock = false;
static int g_ap_band_case = 0;            // the case whose band the second clock is running through, or 0
static long long g_ap_band_clock = 0;     // its reading, in the game's clock seconds
static long long g_ap_band_saved = 0;
static DWORD g_ap_band_last_tick = 0;
static DWORD g_ap_band_carry_ms = 0;

// Puts a mission that has not started yet where the game will start it now. False if it is not such a mission.
static bool ApOpenMissionNow(uint32_t definition, long long real_seconds) {
    uint32_t values[4], duration = 0, instance = 0, owner = 0;
    if (!ApReadMissionValues(definition, values) || values[1] != 0 || !SafeRead32(definition + kMissionDuration, &duration)
        || real_seconds < 2)
        return false;
    const uint32_t start = static_cast<uint32_t>(real_seconds - 1);
    SafeWrite32(definition + kMissionStartTime, start);
    if (SafeRead32(definition + 0x104, &instance) && instance != 0 && SafeRead32(instance + 0x1C, &owner) && owner == definition) {
        SafeWrite32(instance + 0x28, start);
        SafeWrite32(instance + kMissionInstanceEnd, start + duration);
    }
    return true;
}

static void ApRunSecondClock(DWORD now) {
    if (!g_ap_option_second_clock || !g_ap_option_case_gates || g_ap_held_case == 0) {
        g_ap_band_case = 0;
        g_ap_band_last_tick = 0;
        return;
    }
    const long long real = ApClockSeconds(now);
    if (real <= 0)
        return;
    long long band_start = 0, band_end = 0;
    const int count = static_cast<int>(sizeof(kApCaseStarts) / sizeof(kApCaseStarts[0]));
    for (int i = 0; i < count; ++i) {
        if (kApCaseStarts[i].number == g_ap_held_case) {
            band_start = kApCaseStarts[i].start;
            band_end = i + 1 < count ? kApCaseStarts[i + 1].start : band_start + 86400;
        }
    }
    if (band_start == 0)
        return;
    const std::string key = "band_clock_" + std::to_string(g_ap_held_case);
    if (g_ap_band_case != g_ap_held_case) {
        g_ap_band_case = g_ap_held_case;
        g_ap_band_clock = g_ap_band_saved = ApStateGet(key);
        if (g_ap_band_clock < real)
            g_ap_band_clock = real;
        g_ap_band_last_tick = now;
        g_ap_band_carry_ms = 0;
        Log("AP: second clock running for Case %d's band (%lld to %lld), now at %lld", g_ap_held_case, band_start, band_end, g_ap_band_clock);
    }
    // Forward at the speed the game's clock would have (game seconds per real second), whole seconds at a time.
    const DWORD elapsed = now - g_ap_band_last_tick + g_ap_band_carry_ms;
    g_ap_band_last_tick = now;
    g_ap_band_carry_ms = elapsed % 1000;
    g_ap_band_clock += static_cast<long long>(elapsed / 1000) * (g_ap_option_clock_rate != 0 ? g_ap_option_clock_rate : kClockRateNormal);
    if (g_ap_band_clock > band_end - 1)
        g_ap_band_clock = band_end - 1;
    if (g_ap_band_clock - g_ap_band_saved >= 120 || (g_ap_band_clock == band_end - 1 && g_ap_band_saved != g_ap_band_clock)) {
        ApStateSet(key, g_ap_band_clock);
        g_ap_band_saved = g_ap_band_clock;
    }

    for (const ApWatchedMission& mission : g_ap_watched_missions) {
        uint32_t values[4], start = 0, duration = 0, display = 0;
        if (!ApReadMissionValues(mission.definition, values) || values[1] != 0)
            continue;
        if (!SafeRead32(mission.definition + kMissionStartTime, &start) || !SafeRead32(mission.definition + kMissionDuration, &duration)
            || !SafeRead32(mission.definition + kMissionDisplayName, &display))
            continue;
        // Not yet due by the real clock (a mission already behind it is the game's to start, and has been moved
        // already if this clock opened it), and inside the part of the band this clock has covered.
        if (static_cast<long long>(start) < real || static_cast<long long>(start) < band_start
            || static_cast<long long>(start) > g_ap_band_clock
            || duration == 0 || duration > 600000 || display < 80000 || display >= 90000)
            continue;
        char name[40] = "?";
        ReadTextAt(mission.definition + 0x1C, name, sizeof(name));
        if (ApIsCaseMission(name) || strstr(name, "Zombrex") != nullptr)
            continue;
        // Only real survivor (3) and psychopath (4) missions: MissionType is at definition + 0x88 (the fail routine
        // reads it there). The band also holds fail handlers (8) and case preludes such as PreCase3-1 (12), which
        // carry a mission's name text but must wait for their own trigger.
        uint32_t type = 0;
        if (!SafeRead32(mission.definition + kMissionType, &type) || (type != 3 && type != 4))
            continue;
        if (ApOpenMissionNow(mission.definition, real))
            Log("AP: second clock at %lld opened %s (its own start was %u)", g_ap_band_clock, name, start);
    }
}

// Katey's gifts and sprayed Zombrex posters are counted, in whatever order they are done: "Katey's Gift 1"
// ... and "Zombrex Poster Sprayed 1" ... The game announces each with a PP bonus notice (see message 0x5F).
// A Zombrex poster is known by where Chuck stands, so spraying it again after loading a save counts nothing. Known
// gap for gifts (and Zombrex found): which gift it was is not read yet, so giving one again after a load counts twice.
// Which Zombrex poster Chuck has just sprayed: the nearest one to where he stands, if it is close enough. No two
// posters are within 25 units of each other, so anything inside 12 is that poster. -1 if none is.
static int ApNearestSprayPoster(float x, float y, float z) {
    int best = -1;
    float best_distance = 12.0f * 12.0f;
    const int count = static_cast<int>(sizeof(kApSprayPosters) / sizeof(kApSprayPosters[0]));
    for (int i = 0; i < count; ++i) {
        const float dx = kApSprayPosters[i].x - x, dy = kApSprayPosters[i].y - y, dz = kApSprayPosters[i].z - z;
        const float distance = dx * dx + dy * dy + dz * dz;
        if (distance < best_distance) {
            best_distance = distance;
            best = i;
        }
    }
    return best;
}

// Counts a sprayed poster once per seed: false when this one was counted before (a save loaded since). A poster that
// could not be told (-1) is always counted.
static bool ApNoteSpray(int which) {
    if (which >= 0 && ApStateGet("spray_" + std::to_string(which)) != 0) {
        Log("AP: Zombrex poster %d sprayed again (after loading a save?): already counted", which);
        return false;
    }
    if (which >= 0)
        ApStateSet("spray_" + std::to_string(which), 1);
    ApStateSet("posters_sprayed", ApStateGet("posters_sprayed") + 1);
    return true;
}

static uint32_t ApFindPlayer();

static void ApOnBonus(int label) {
    if (label == kApBonusGiftForKatey) {
        const long long given = ApStateGet("gifts_given") + 1;
        ApStateSet("gifts_given", given);
        Log("AP: gift %lld given to Katey", given);
        if (g_ap_option_gifts && given <= kApMaxKateyGifts)
            ApSendLine("Katey's Gift " + std::to_string(given));
    }
    else if (label == kApBonusPosterSprayed) {
        // Which poster it was, from where Chuck stands (kept as "spray_<index>", also for the tracker). A poster
        // sprayed before (in this seed, whatever save was loaded since) gives nothing again.
        const uint32_t player = ApFindPlayer();
        uint32_t x = 0, y = 0, z = 0;
        int which = -1;
        if (player != 0 && SafeRead32(player + 0x1C, &x) && SafeRead32(player + 0x20, &y) && SafeRead32(player + 0x24, &z))
            which = ApNearestSprayPoster(BitsToFloat(x), BitsToFloat(y), BitsToFloat(z));
        if (!ApNoteSpray(which))
            return;
        const long long sprayed = ApStateGet("posters_sprayed");
        Log("AP: Zombrex poster %lld sprayed (poster %d on the map; Chuck at %g, %g, %g)", sprayed, which,
            BitsToFloat(x), BitsToFloat(y), BitsToFloat(z));
        if (sprayed <= g_ap_option_sprays && sprayed <= kApMaxSprayChecks)
            ApSendLine("Zombrex Poster Sprayed " + std::to_string(sprayed));
    }
}

static void ApOnLevel(int level) {
    static int told = 0;   // the level is read afresh after every area load: say it once, not every time
    if (level != told) {
        told = level;
        Log("AP: level %d reached", level);
    }
    for (int reached = 2; reached <= level && reached <= kApMaxLevel && reached - 1 <= g_ap_option_levels; ++reached)
        ApSendLine("Reach Level " + std::to_string(reached));
}

// Chuck's level is the plain number at stats+0x20 (it matched the status screen at levels 5 and 6).
static int g_ap_level_seen;

static void ApCheckLevel(uintptr_t stats) {
    uint32_t level = 0;
    if (!SafeRead32(stats + kStatsLevel, &level) || level < 1 || level > 50 || static_cast<int>(level) == g_ap_level_seen)
        return;
    g_ap_level_seen = static_cast<int>(level);
    if (level >= 2)
        ApOnLevel(static_cast<int>(level));
}

// Where each pawnshop keeps its Zombrex (the "ps_*_zombrex" placements in the level files): Silver Strip,
// Platinum Strip, Palisades Mall, Royal Flush Plaza. A Zombrex that arrives while Chuck stands there was bought,
// and bought Zombrex is not a "Zombrex Found" check. Seen 2026-11-18: bought at the Platinum Strip shop, and Chuck
// was at (-205.09, -4.24, 38.52) three seconds later. The nearest free Zombrex to any shop is 24 units away.
static bool ApIsPawnshopSpot(float x, float y, float z) {
    static const float kShops[4][3] = { { 39.139f, 1.763f, -156.495f }, { -205.929f, -3.235f, 43.035f },
                                        { 266.984f, 7.753f, -195.046f }, { -129.592f, 6.958f, -113.838f } };
    for (const auto& shop : kShops) {
        const float dx = shop[0] - x, dy = shop[1] - y, dz = shop[2] - z;
        if (dx * dx + dy * dy + dz * dz < 12.0f * 12.0f)
            return true;
    }
    return false;
}

// Pawnshop gift boxes. The shops' shelves hold gift boxes (apworld/dr2/Patch.py), every one at a price of its
// own, so the money that leaves Chuck's wallet while he stands in a pawnshop tells which box he bought. The
// game's discounts are allowed for: 10% and 20% off, and 10% twice. Returns the box's index, or -1.
static int g_ap_option_boxes = 0;
static int g_ap_last_gate_opened = 0;   // the case the last progressive gate opened (for its message box)

// The baskets' prices for this multiworld. The client sends them ("option box_prices", the seed's Gift Basket
// Price %); until it does, and from an older client, they are the normal prices built in from Tables.h.
static const int kApBoxCount = static_cast<int>(sizeof(kApGiftBoxes) / sizeof(kApGiftBoxes[0]));
static long long g_ap_box_prices[kApBoxCount];
static bool g_ap_box_prices_set = false;

static long long ApBoxPrice(int box) {
    return g_ap_box_prices_set ? g_ap_box_prices[box] : kApGiftBoxes[box].price;
}

// "24000,128000,...": one price per basket, in order. Anything else leaves the prices as they were.
static void ApSetBoxPrices(const std::string& value) {
    long long prices[kApBoxCount];
    int count = 0;
    size_t start = 0;
    while (start <= value.size() && count <= kApBoxCount) {
        const size_t comma = value.find(',', start);
        const std::string part = value.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
        const long long price = _strtoi64(part.c_str(), nullptr, 10);
        if (price <= 0 || count == kApBoxCount)
            return;
        prices[count++] = price;
        if (comma == std::string::npos)
            break;
        start = comma + 1;
    }
    if (count != kApBoxCount)
        return;
    bool changed = !g_ap_box_prices_set;
    for (int i = 0; i < kApBoxCount; ++i) {
        changed = changed || g_ap_box_prices[i] != prices[i];
        g_ap_box_prices[i] = prices[i];
    }
    g_ap_box_prices_set = true;
    if (changed)
        Log("AP: gift basket prices from the client: %lld to %lld (first two)", prices[0], prices[1]);
}

static int ApBoxForPrice(long long paid) {
    const int count = kApBoxCount;
    for (int i = 0; i < count; ++i) {
        const long long price = ApBoxPrice(i);
        const long long asked[] = { price, price * 9 / 10, price * 8 / 10, price * 81 / 100 };
        for (const long long amount : asked) {
            if (paid >= amount - 1 && paid <= amount + 1)
                return i;
        }
    }
    return -1;
}

static bool ApNearPawnshop(float x, float y, float z, float reach) {
    for (const auto& shop : kApPawnshops) {
        const float dx = shop.x - x, dy = shop.y - y, dz = shop.z - z;
        if (dx * dx + dy * dy + dz * dz < reach * reach)
            return true;
    }
    return false;
}

static const uintptr_t kApStatsMoney = 0x70;   // Chuck's money, in the stats block (the same place "setmoney" writes)
static long long g_ap_money_seen = -1;
static DWORD g_ap_money_seen_at = 0;
static long long g_ap_money_paid = 0;      // money that has been leaving the wallet over the last ticks, not yet judged
static bool g_ap_money_paid_in_shop = false;

// A payment is judged once the wallet has stopped going down: its whole amount is matched against the boxes.
static void ApJudgePayment() {
    const long long paid = g_ap_money_paid;
    const bool in_shop = g_ap_money_paid_in_shop;
    g_ap_money_paid = 0;
    g_ap_money_paid_in_shop = false;
    const int box = ApBoxForPrice(paid);
    if (box < 0)
        return;
    if (!in_shop) {
        Log("AP: $%lld left the wallet (the price of %s), but Chuck is not in a pawnshop; not counted", paid, kApGiftBoxes[box].name);
        return;
    }
    const std::string key = "box_" + std::to_string(box);
    const bool again = ApStateGet(key) != 0;
    Log("AP: gift box bought for $%lld: %s%s", paid, kApGiftBoxes[box].name, again ? " (bought before; no check)" : "");
    if (again)
        return;
    ApStateSet(key, 1);
    if (box < g_ap_option_boxes)
        ApSendLine(kApGiftBoxes[box].name);
}

// Called once a tick, before items are handed out (money items would hide a purchase made in the same tick).
// The wallet may drop in one step or count down over a few ticks (not known yet), so the drops are added up and
// judged on the first tick the wallet holds still or grows.
static void ApWatchPurchases(uintptr_t stats, DWORD now) {
    uint32_t money = 0;
    if (!SafeRead32(stats + kApStatsMoney, &money) || money > 2000000000u) {
        g_ap_money_seen = -1;
        g_ap_money_paid = 0;
        return;
    }
    const long long before = g_ap_money_seen;
    const bool fresh = before < 0 || now - g_ap_money_seen_at > 5000;   // a menu or a load lay between: no comparing
    g_ap_money_seen = money;
    g_ap_money_seen_at = now;
    if (fresh) {
        g_ap_money_paid = 0;
        return;
    }
    if (static_cast<long long>(money) < before) {
        if (g_ap_money_paid == 0) {
            const uint32_t player = ApFindPlayer();
            uint32_t x = 0, y = 0, z = 0;
            g_ap_money_paid_in_shop = player != 0 && SafeRead32(player + 0x1C, &x) && SafeRead32(player + 0x20, &y)
                && SafeRead32(player + 0x24, &z) && ApNearPawnshop(BitsToFloat(x), BitsToFloat(y), BitsToFloat(z), 40.0f);
        }
        g_ap_money_paid += before - static_cast<long long>(money);
        return;
    }
    if (g_ap_money_paid > 0)
        ApJudgePayment();
}

// After the plugin itself has changed the money (an item, a command), so that is never taken for a purchase.
static void ApMoneySettled(uintptr_t stats, DWORD now) {
    uint32_t money = 0;
    if (SafeRead32(stats + kApStatsMoney, &money) && money <= 2000000000u) {
        g_ap_money_seen = money;
        g_ap_money_seen_at = now;
    }
}

static void ApOnKeyItem(int item_id) {
    Log("AP: key item %d received from the game", item_id);
    if (item_id != kApZombrexKeyItem)
        return;

    const uint32_t player = ApFindPlayer();
    uint32_t x = 0, y = 0, z = 0;
    if (player != 0 && SafeRead32(player + 0x1C, &x) && SafeRead32(player + 0x20, &y) && SafeRead32(player + 0x24, &z)) {
        if (ApIsPawnshopSpot(BitsToFloat(x), BitsToFloat(y), BitsToFloat(z))) {
            Log("AP: that Zombrex was bought at a pawnshop (Chuck at %g, %g, %g); not counted as found",
                BitsToFloat(x), BitsToFloat(y), BitsToFloat(z));
            return;
        }
        Log("AP: Zombrex picked up with Chuck at %g, %g, %g", BitsToFloat(x), BitsToFloat(y), BitsToFloat(z));
    }

    const long long found = ApStateGet("zombrex_found") + 1;
    ApStateSet("zombrex_found", found);
    if (found <= g_ap_option_zombrex && found <= kApMaxZombrexChecks)
        ApSendLine("Zombrex Found " + std::to_string(found));
}

static void ApOnDeath(int source) {
    const DWORD now = GetTickCount();
    if (g_ap_last_death_tick != 0 && now - g_ap_last_death_tick < 10000)
        return;  // The same death, reported a second way.
    g_ap_last_death_tick = now != 0 ? now : 1;

    if (g_ap_ignore_death_until != 0 && static_cast<int32_t>(g_ap_ignore_death_until - now) > 0) {
        g_ap_ignore_death_until = now + 15000;   // this was the death the DeathLink caused; only its echoes are left
        if (g_ap_ignore_death_until == 0)
            g_ap_ignore_death_until = 1;
        Log("AP: death seen (%s); not sent, it came from a DeathLink", source == 1 ? "health reached 0" : "death message");
        return;
    }

    Log("AP: death seen (%s); sending a DeathLink", source == 1 ? "health reached 0" : "death message");
    ApWriteWholeFile(PathInGameDir(L"dr2_ap_deaths.txt"), "died\r\n", true);
}

static void ApCheckKills(uintptr_t stats) {
    uint32_t kills = 0;
    if (!SafeRead32(stats + kStatsKills, &kills) || kills > 10000000)
        return;

    if (g_ap_kills_known && kills != g_ap_last_kills) {
        if (kills < g_ap_last_kills)
            Log("AP: zombie kills went from %u to %u: a save was loaded or a new game started", g_ap_last_kills, kills);
        else
            g_ap_in_play = true;
    }
    g_ap_last_kills = kills;
    g_ap_kills_known = true;

    if (!g_ap_in_play)
        return;

    const int count = static_cast<int>(sizeof(kApKillMilestones) / sizeof(kApKillMilestones[0]));
    for (int i = 0; i < count && i < g_ap_option_kills; ++i) {
        if (kills >= static_cast<uint32_t>(kApKillMilestones[i]))
            ApSendLine(kApKillLocations[i]);
    }
}

// ---------------------------------------------------------------- items

static const ApItem* ApFindItem(const std::string& name) {
    for (const ApItem& item : kApItems) {
        if (name == item.name)
            return &item;
    }
    return nullptr;
}

static int g_ap_naked_search_misses;

static uint32_t ApFindPlayer();

// Horde and Looter traps: the spawn actions in the mod's mission carry a placeholder position. Chuck's
// position (three floats at player + 0x1C) is written over it, spread out a little, then the part is run.
static bool ApSpawnAroundPlayer(const char* part, const char* const* spawn_names, int spawn_count, uint32_t each) {
    const uint32_t player = ApFindPlayer();
    uint32_t x = 0, y = 0, z = 0;
    if (player == 0 || !SafeRead32(player + 0x1C, &x) || !SafeRead32(player + 0x20, &y) || !SafeRead32(player + 0x24, &z))
        return false;

    const float px = BitsToFloat(x), py = BitsToFloat(y), pz = BitsToFloat(z);
    if (!(px > -5000.0f && px < 5000.0f && py > -500.0f && py < 500.0f && pz > -5000.0f && pz < 5000.0f)) {
        Log("AP: %s: Chuck's position does not look right (%g, %g, %g); not spawning", part, px, py, pz);
        return false;
    }

    static const float kOffsets[4][2] = { { 4.0f, 0.0f }, { -4.0f, 0.0f }, { 0.0f, 4.0f }, { 0.0f, -4.0f } };
    for (int i = 0; i < spawn_count; ++i) {
        const uint32_t node = ApFindScriptNode(spawn_names[i]);
        if (node == 0)
            return false;
        SafeWrite32(node + 0x40, FloatToBits(px + kOffsets[i % 4][0]));
        SafeWrite32(node + 0x44, y);
        SafeWrite32(node + 0x48, FloatToBits(pz + kOffsets[i % 4][1]));
        SafeWrite32(node + 0x54, each);  // how many appear at this spot
    }

    Log("AP: %s around (%g, %g, %g)", part, px, py, pz);
    return ApFireScriptNode(part);
}

static bool ApHordeTrap() {
    static const char* const kNames[4] = { "AP_Horde1", "AP_Horde2", "AP_Horde3", "AP_Horde4" };
    return ApSpawnAroundPlayer("AP_OnHorde", kNames, 4, 3);   // 12 zombies
}

static bool ApLooterTrap() {
    static const char* const kNames[1] = { "AP_Looter1" };
    return ApSpawnAroundPlayer("AP_OnLooters", kNames, 1, 3);
}

static bool ApMercenaryTrap() {
    static const char* const kNames[1] = { "AP_Merc1" };
    return ApSpawnAroundPlayer("AP_OnMercs", kNames, 1, 2);
}

// The Ambush trap: 2 mercenaries where the area has them ready, otherwise 3 looters, otherwise 12 zombies.
// The game only loads certain enemy kinds per area and per time of day (zombiesets.txt), and asking for
// a kind that is not loaded spawns nothing (seen 2026-11-15 with looters). Telling which kinds are
// loaded needs the current area and the hour it was entered; until the plugin can read those, the
// ambush is always the zombies, which every area has.
static bool ApAmbushTrap() {
    return ApHordeTrap();
}

// The player object. The mission system keeps a pointer to it at +0x34 (seen 2026-11-15), and the mod's own
// mission leads to the mission system: definition + 0x104 = its running copy, running copy + 0x20 = the
// mission system. That is three reads and always current, so it is asked every time; the address from
// the game's messages is only the fallback.
static uint32_t ApFindPlayer() {
    const uint32_t bridge = ApFindScriptNode("AP_Bridge");
    uint32_t instance = 0, mission_system = 0, player = 0;
    if (bridge != 0 && ApIsMissionDefinition(bridge) && SafeRead32(bridge + 0x104, &instance) && instance != 0
        && SafeRead32(instance + 0x20, &mission_system) && mission_system != 0
        && SafeRead32(mission_system + 0x34, &player) && ApIsPlayerObject(player)) {
        InterlockedExchange(&g_ap_player, static_cast<LONG>(player));
        return player;
    }

    player = static_cast<uint32_t>(g_ap_player);
    return ApIsPlayerObject(player) ? player : 0;
}

// The party: who is following Chuck right now. Found 2026-11-15 with two survivors in tow: one object
// (it starts with 0x00C46028) keeps a slot of 0xA8 bytes per follower from +0x0C, each slot starting with
// that person's body in the world, and the number of followers at +0x82C.
static const uintptr_t kPartyVtableOffset = 0x846028;  // 0x00C46028
static const uintptr_t kPersonVtableOffset = 0x89A820; // 0x00C9A820: a survivor's (or other named person's) body
static const uint32_t kPartySlotsAt = 0x0C, kPartySlotSize = 0xA8, kPartyCountAt = 0x82C, kPartyMost = 12;
static uint32_t g_ap_party;

static bool ApReadParty(uint32_t party, uint32_t* count) {
    uint32_t vtable = 0;
    return party >= 0x10000 && SafeRead32(party, &vtable) && vtable == g_exe_start + kPartyVtableOffset &&
           SafeRead32(party + kPartyCountAt, count) && *count <= kPartyMost;
}

static uint32_t ApFindParty() {
    uint32_t count = 0;
    if (ApReadParty(g_ap_party, &count))
        return g_ap_party;

    g_ap_party = 0;
    const uint32_t vtable = static_cast<uint32_t>(g_exe_start + kPartyVtableOffset);
    ScanAll(vtable, vtable);
    for (size_t i = 0; i < g_result_count && i < 64; ++i) {
        if (ApReadParty(static_cast<uint32_t>(g_results[i]), &count)) {
            g_ap_party = static_cast<uint32_t>(g_results[i]);
            Log("AP: party list found at 0x%08X", g_ap_party);
            break;
        }
    }
    return g_ap_party;
}

// The health bar on screen keeps its own count of health blocks and only refreshes it when the pause menu closes,
// so a new block stayed invisible until then (seen 2026-11-17). The game's routine at 0x007F1E80 (this = the
// on-screen display, no other arguments) copies the count from the stats block and shows or hides each of the 12
// block pictures; calling it after an upgrade makes the block appear at once (proven the same night, up and down).
// The display starts with 0x00CAEC40, holds the stats block's address at +0x1C and its block count at +0x1D8.
static const uintptr_t kHudVtableOffset = 0x8AEC40;            // 0x00CAEC40
static const uintptr_t kHudRefreshBlocksFunction = 0x3F1E80;   // 0x007F1E80
static const uint32_t kHudStatsAt = 0x1C, kHudBlocksAt = 0x1D8;
static const uintptr_t kStatsHealthBlocks = 0x5C;
static uint32_t g_ap_hud;

static bool ApIsHud(uint32_t hud, uintptr_t stats) {
    uint32_t vtable = 0, its_stats = 0, blocks = 0;
    return hud >= 0x10000 && SafeRead32(hud, &vtable) && vtable == g_exe_start + kHudVtableOffset &&
           SafeRead32(hud + kHudStatsAt, &its_stats) && its_stats == stats &&
           SafeRead32(hud + kHudBlocksAt, &blocks) && blocks <= 12;
}

static uint32_t ApFindHud(uintptr_t stats) {
    if (ApIsHud(g_ap_hud, stats))
        return g_ap_hud;

    g_ap_hud = 0;
    const uint32_t vtable = static_cast<uint32_t>(g_exe_start + kHudVtableOffset);
    ScanAll(vtable, vtable);
    for (size_t i = 0; i < g_result_count && i < 64; ++i) {
        if (ApIsHud(static_cast<uint32_t>(g_results[i]), stats)) {
            g_ap_hud = static_cast<uint32_t>(g_results[i]);
            Log("AP: on-screen display found at 0x%08X", g_ap_hud);
            break;
        }
    }
    return g_ap_hud;
}

// Makes the health bar show the number of blocks Chuck now has. If the display cannot be found the block still
// appears the next time the pause menu closes, as before.
static DWORD g_ap_bar_retry_until;   // not 0: the health bar still has to be refreshed; keep trying until this time

static bool ApTryRefreshHealthBar(uintptr_t stats) {
    const uint32_t hud = ApFindHud(stats);
    uint32_t result = 0;
    return hud != 0 && CallOnMainThread(g_exe_start + kHudRefreshBlocksFunction, hud, 0, nullptr, 0, &result);
}

// Right after a load the display is often not there yet (seen 2026-11-18 with an upgrade that arrived as the game
// went live), so a refresh that fails is tried again every tick for fifteen seconds.
static void ApRefreshHealthBar(uintptr_t stats) {
    if (ApTryRefreshHealthBar(stats)) {
        g_ap_bar_retry_until = 0;
        return;
    }
    if (g_ap_bar_retry_until == 0)
        Log("AP: the health bar is not there to refresh yet; trying again for a few seconds");
    g_ap_bar_retry_until = GetTickCount() + 15000;
    if (g_ap_bar_retry_until == 0)
        g_ap_bar_retry_until = 1;
}

static void ApRetryHealthBar(uintptr_t stats, DWORD now) {
    if (g_ap_bar_retry_until == 0)
        return;
    if (ApTryRefreshHealthBar(stats)) {
        Log("AP: the health bar is refreshed now");
        g_ap_bar_retry_until = 0;
    } else if (static_cast<LONG>(now - g_ap_bar_retry_until) > 0) {
        Log("AP: the health bar could not be refreshed; the new block shows after the pause menu is next closed");
        g_ap_bar_retry_until = 0;
    }
}

// Chuck's five stats (health blocks, item slots, attack, speed, throw distance; kApStats in Tables.h).
// With the "level_up_stats" option off, which is the default, levelling up no longer raises them: the plugin
// holds each at its starting value plus the upgrade items handed out, and puts it back when the game changes it.
// The starting values are noted, per multiworld, the first time the game is seen live (base_XX in the state
// file); the upgrades handed out are counted there too (up_XX). Because the count is kept outside the save,
// loading an older save gives Chuck his upgrades back.
static bool g_ap_option_level_stats = false;

static uint32_t ApStatCap(uint32_t offset) {
    for (const auto& stat : kApStats)
        if (stat.offset == offset)
            return stat.cap;
    return 0;
}

static std::string ApStatKey(const char* what, uint32_t offset) {
    char key[32];
    snprintf(key, sizeof(key), "%s_%02X", what, offset);
    return key;
}

// Health blocks and item slots are never 0; the other three can be. False means the stats block is not ready.
static bool ApReadStat(uintptr_t stats, uint32_t offset, uint32_t* value) {
    const uint32_t least = offset == 0x5C || offset == 0x60 ? 1 : 0;
    return SafeRead32(stats + offset, value) && *value >= least && *value <= ApStatCap(offset);
}

static void ApHoldStats(uintptr_t stats) {
    if (g_ap_option_level_stats)
        return;
    const size_t count = sizeof(kApStats) / sizeof(kApStats[0]);
    uint32_t now[sizeof(kApStats) / sizeof(kApStats[0])] = {};
    for (size_t i = 0; i < count; ++i)
        if (!ApReadStat(stats, kApStats[i].offset, &now[i]))
            return;

    if (ApStateGet("stats_noted") == 0) {
        for (size_t i = 0; i < count; ++i) {
            const long long handed = ApStateGet(ApStatKey("up", kApStats[i].offset));
            ApStateSet(ApStatKey("base", kApStats[i].offset), now[i] > handed ? now[i] - handed : 0);
        }
        ApStateSet("stats_noted", 1);
        Log("AP: Chuck's starting stats noted (health %u, slots %u, attack %u, speed %u, throw %u); levelling up will not raise them",
            now[0], now[1], now[2], now[3], now[4]);
    }

    for (size_t i = 0; i < count; ++i) {
        const uint32_t offset = kApStats[i].offset;
        long long want = ApStateGet(ApStatKey("base", offset)) + ApStateGet(ApStatKey("up", offset));
        if (want > kApStats[i].cap)
            want = kApStats[i].cap;
        if (now[i] == static_cast<uint32_t>(want))
            continue;
        SafeWrite32(stats + offset, static_cast<uint32_t>(want));
        Log("AP: stat at +0x%02X put back to %lld (the game had %u)", offset, want, now[i]);
        if (offset == kStatsHealthBlocks) {
            // Fewer blocks than health would leave the bar overfull: bring health down to fit, then redraw.
            uint32_t bits = 0;
            const float most = static_cast<float>(want) * 100.0f;
            if (SafeRead32(stats + kStatsHealth, &bits) && BitsToFloat(bits) > most) {
                uint32_t new_bits = 0;
                memcpy(&new_bits, &most, sizeof(new_bits));
                SafeWrite32(stats + kStatsHealth, new_bits);
            }
            ApRefreshHealthBar(stats);
        }
    }
}

// Combo cards and moves (found and proven in game 2026-11-17: two level-ups compared with "snap"/"changes", then
// Gem Blower and Curb Stomp switched on by hand; the card showed in the pause menu and the move worked at once).
//   Cards: 50 entries of 3 bytes from stats + 0x280, in the game's CardIndexNumber order. First byte 1 = owned.
//          (Second byte 1 = marked NEW in the pause menu; third byte is 1 for a combo made without its card.)
//   Moves: 15 records of 0x1C bytes; a record's name text id (2225 to 2240, no 2239) is at stats + 0xDC + 0x1C * i
//          and its "learned" flag 0x14 after that. A move's number in Tables.h is its text id minus 2225.
// With "combo_cards_as_items" / "moves_as_items" on, the plugin decides what Chuck has, the same way it holds
// his stats: what he had when this multiworld first saw the save ("base_card_<n>", "base_move_<n>") plus what
// has been received ("card_<n>", "move_<n>"). A level-up or poster that teaches one is undone within a second;
// the poster is still a check. With an option off, that kind is left to the game.
static bool g_ap_option_cards_items = false;
static bool g_ap_option_moves_items = false;
static const uintptr_t kStatsCards = 0x280, kStatsMoveNames = 0xDC, kMoveRecordSize = 0x1C, kMoveLearned = 0x14;
static const int kCardCount = 50, kMoveCount = 15;

static bool ApReadByte(uintptr_t address, uint32_t* value) {
    uint32_t word = 0;
    if (!SafeRead32(address & ~static_cast<uintptr_t>(3), &word))
        return false;
    *value = (word >> ((address & 3) * 8)) & 0xFF;
    return true;
}

static bool ApWriteByte(uintptr_t address, uint32_t value) {
    const uintptr_t aligned = address & ~static_cast<uintptr_t>(3);
    const uint32_t shift = static_cast<uint32_t>(address & 3) * 8;
    uint32_t word = 0;
    if (!SafeRead32(aligned, &word))
        return false;
    return SafeWrite32(aligned, (word & ~(0xFFu << shift)) | ((value & 0xFF) << shift));
}

// The record of a move in the stats block, by the move's number, or 0. The table is only trusted if all 15
// records carry a move's text id; otherwise this is not the game version it was worked out on.
static uintptr_t ApMoveFlag(uintptr_t stats, int move) {
    uintptr_t found = 0;
    for (int i = 0; i < kMoveCount; ++i) {
        uint32_t text = 0;
        const uintptr_t name = stats + kStatsMoveNames + kMoveRecordSize * i;
        if (!SafeRead32(name, &text) || text < 2225 || text > 2240)
            return 0;
        if (static_cast<int>(text) - 2225 == move)
            found = name + kMoveLearned;
    }
    return found;
}

// True if the 50 card entries look like card entries: each of the three bytes is 0 or 1. The second byte is the
// "NEW" mark: 1 until the player has looked at the card in the pause menu (seen in game 2026-11-17: after the
// menu was opened, owned cards read 01 00 00, and a check that wanted that byte to be 1 stopped every card item).
static bool ApCardsLookRight(uintptr_t stats) {
    for (int n = 0; n < kCardCount * 3; ++n) {
        uint32_t value = 2;
        if (!ApReadByte(stats + kStatsCards + n, &value) || value > 1)
            return false;
    }
    return true;
}

static void ApHoldCardsAndMoves(uintptr_t stats) {
    if (stats == 0)
        return;
    // Whatever the options say, a card or move this multiworld has handed over is put back if a load of an older
    // save has lost it.
    if (!g_ap_option_cards_items && ApCardsLookRight(stats)) {
        for (int n = 0; n < kCardCount; ++n) {
            uint32_t owned = 1;
            if (ApStateGet("card_" + std::to_string(n)) != 0 && ApReadByte(stats + kStatsCards + 3 * n, &owned) && owned == 0)
                ApWriteByte(stats + kStatsCards + 3 * n, 1);
        }
    }
    if (!g_ap_option_moves_items) {
        for (int move = 0; move <= 15; ++move) {
            uint32_t learned = 1;
            if (ApStateGet("move_" + std::to_string(move)) == 0)
                continue;
            const uintptr_t flag = ApMoveFlag(stats, move);
            if (flag != 0 && SafeRead32(flag, &learned) && learned == 0)
                SafeWrite32(flag, 1);
        }
    }
    if (g_ap_option_cards_items && ApCardsLookRight(stats)) {
        const bool first = ApStateGet("cards_noted") == 0;
        for (int n = 0; n < kCardCount; ++n) {
            const uintptr_t at = stats + kStatsCards + 3 * n;
            uint32_t owned = 0;
            ApReadByte(at, &owned);
            const std::string number = std::to_string(n);
            if (first && owned != 0)
                ApStateSet("base_card_" + number, 1);
            const uint32_t wanted = (ApStateGet("base_card_" + number) != 0 || ApStateGet("card_" + number) != 0) ? 1 : 0;
            if (owned != wanted)
                ApWriteByte(at, wanted);
        }
        if (first) {
            ApStateSet("cards_noted", 1);
            Log("AP: combo cards are held; the ones Chuck already had were noted");
        }
    }
    if (g_ap_option_moves_items && ApMoveFlag(stats, 0) != 0) {
        const bool first = ApStateGet("moves_noted") == 0;
        for (int i = 0; i < kMoveCount; ++i) {
            uint32_t text = 0, learned = 0;
            const uintptr_t name = stats + kStatsMoveNames + kMoveRecordSize * i;
            if (!SafeRead32(name, &text) || !SafeRead32(name + kMoveLearned, &learned))
                continue;
            const std::string number = std::to_string(static_cast<int>(text) - 2225);
            if (first && learned != 0)
                ApStateSet("base_move_" + number, 1);
            const uint32_t wanted = (ApStateGet("base_move_" + number) != 0 || ApStateGet("move_" + number) != 0) ? 1 : 0;
            if (learned != wanted)
                SafeWrite32(name + kMoveLearned, wanted);
        }
        if (first) {
            ApStateSet("moves_noted", 1);
            Log("AP: moves are held; the ones Chuck already knew were noted");
        }
    }
}

// The level-up routine (0x00844B70, one argument: a "say nothing" flag) announces each level and its reward. Both
// announcements test that flag with the same instruction, "cmp byte ptr [esp+0x1DC], 0":
//   0x00844CB4 before "LEVEL UP", and 0x00844E95 before the reward's line, with the line's text id in eax
//   (3119 health, 3120 inventory, 3121 speed, 3122 attack, 3123 ranged, 3146 combo card, 3147 new move).
// When the plugin is going to take a reward straight back (a stat it holds, a card or move that is an item here),
// the announcement would be a lie, so the hook on the second place sets the flag for that one test, and the hook
// on the first place puts it back before the next level is announced (a gain of several levels loops).
// Found 2026-11-17 from the game's messages during a level-up; the flag was read off the routine itself.
static const uintptr_t kLevelNoticeTest = 0x444CB4, kRewardNoticeTest = 0x444E95, kQuietFlagOffset = 0x1DC;
static SafetyHookMid g_ap_reward_hook, g_ap_level_hook;
static bool g_ap_notice_hooks_installed = false;
static bool g_ap_quiet_set = false;
static uint32_t g_ap_quiet_address = 0, g_ap_quiet_was = 0, g_ap_quiet_count = 0;
static long g_ap_notices_hidden = 0;

static bool ApRewardIsTakenBack(uint32_t text) {
    if (!g_ap_active)
        return false;
    if (text >= 3119 && text <= 3123)
        return !g_ap_option_level_stats;
    if (text == 3146)
        return g_ap_option_cards_items;
    if (text == 3147)
        return g_ap_option_moves_items;
    return false;
}

static void ApOnRewardNotice(SafetyHookContext& context) {
    const uint32_t flag = static_cast<uint32_t>(context.esp + kQuietFlagOffset);
    uint32_t was = 0;
    g_ap_quiet_set = false;
    if (!ApRewardIsTakenBack(static_cast<uint32_t>(context.eax)) || !ApReadByte(flag, &was) || was != 0)
        return;
    if (ApWriteByte(flag, 1)) {
        g_ap_quiet_set = true;
        g_ap_quiet_address = flag;
        g_ap_quiet_was = was;
        g_ap_quiet_count = static_cast<uint32_t>(context.ebp);   // levels still to announce, before this one is counted off
        ++g_ap_notices_hidden;
    }
}

static void ApOnLevelNotice(SafetyHookContext& context) {
    // Only the next turn of the same loop: same place on the stack, and one fewer level left.
    if (g_ap_quiet_set && g_ap_quiet_address == static_cast<uint32_t>(context.esp + kQuietFlagOffset)
        && static_cast<uint32_t>(context.ebp) + 1 == g_ap_quiet_count)
        ApWriteByte(g_ap_quiet_address, g_ap_quiet_was);
    g_ap_quiet_set = false;
}

static void ApInstallNoticeHooks() {
    for (const uintptr_t offset : { kLevelNoticeTest, kRewardNoticeTest }) {
        uint32_t first = 0, second = 0;
        if (!SafeRead32(g_exe_start + offset, &first) || !SafeRead32(g_exe_start + offset + 4, &second)
            || first != 0xDC24BC80 || second != 0x00000001) {
            Log("AP: level-up announcement code not as expected at 0x%08X; rewards that are taken back will still be announced",
                static_cast<unsigned int>(g_exe_start + offset));
            return;
        }
    }
    g_ap_level_hook = safetyhook::create_mid(reinterpret_cast<void*>(g_exe_start + kLevelNoticeTest), &ApOnLevelNotice);
    g_ap_reward_hook = safetyhook::create_mid(reinterpret_cast<void*>(g_exe_start + kRewardNoticeTest), &ApOnRewardNotice);
    g_ap_notice_hooks_installed = true;
    Log("AP: level-up announcement watcher installed");
}

static void ApRemoveNoticeHooks() {
    if (g_ap_notice_hooks_installed) {
        g_ap_reward_hook.reset();
        g_ap_level_hook.reset();
    }
    g_ap_notice_hooks_installed = false;
}

// Hands one card or move to Chuck now. False if the stats block does not look as expected (try again later).
static bool ApGiveCardOrMove(uintptr_t stats, bool card, int number) {
    if (stats == 0)
        return false;
    if (card)
        return number >= 0 && number < kCardCount && ApCardsLookRight(stats) && ApWriteByte(stats + kStatsCards + 3 * number, 1)
            && ApWriteByte(stats + kStatsCards + 3 * number + 1, 1);   // and marked NEW, as the game does
    const uintptr_t flag = ApMoveFlag(stats, number);
    return flag != 0 && SafeWrite32(flag, 1);
}

// How many people are following Chuck, or -1 when that cannot be read.
static int ApPartyCount() {
    const uint32_t party = ApFindParty();
    uint32_t count = 0;
    return party != 0 && ApReadParty(party, &count) ? static_cast<int>(count) : -1;
}

static void ApLogParty() {
    const uint32_t party = ApFindParty();
    uint32_t count = 0;
    if (party == 0 || !ApReadParty(party, &count)) {
        Log("  the party list was not found");
        return;
    }
    Log("  party list at 0x%08X: %u follower(s)", party, count);
    for (uint32_t i = 0; i < kPartyMost; ++i) {
        uint32_t body = 0, vtable = 0, x = 0, y = 0, z = 0;
        if (!SafeRead32(party + kPartySlotsAt + i * kPartySlotSize, &body) || body == 0)
            continue;
        const bool person = SafeRead32(body, &vtable) && vtable == g_exe_start + kPersonVtableOffset;
        SafeRead32(body + 0x1C, &x); SafeRead32(body + 0x20, &y); SafeRead32(body + 0x24, &z);
        Log("    slot %u: 0x%08X%s at (%g, %g, %g)", i, body, person ? "" : " (not a person)", BitsToFloat(x), BitsToFloat(y), BitsToFloat(z));
    }
}

static bool ApNakedTrap() {
    const uint32_t player = ApFindPlayer();
    if (player == 0) {
        Log("AP: naked trap waiting: the player object was not found (not in a game?)");
        return false;
    }

    // The outfit's definition is looked up by name. That search goes through all of memory, so after
    // three misses in a row it is not tried again until the next load.
    if (!ApIsClothingDefinition(g_ap_naked_def)) {
        g_ap_naked_def = 0;
        if (g_ap_naked_search_misses >= 3)
            return false;
        g_ap_naked_def = ApFindClothingDefinition(kNakedOutfitName);
        if (g_ap_naked_def == 0) {
            ++g_ap_naked_search_misses;
            return false;
        }
    }
    const uint32_t definition = g_ap_naked_def;

    const uint32_t arguments[3] = { player, definition, 1 };
    uint32_t result = 0;
    if (!CallOnMainThread(g_exe_start + kWearClothingFunction, 0, 0, arguments, 3, &result))
        return false;

    Log("AP: naked trap done");
    return true;
}

// Springs a trap. False means it could not be done right now. Traps that are not built yet count as done
// (their message box still shows).
// Which level is loaded. The game keeps the names of the files it has open in a table inside its own data
// (seen 2026-11-18 between 0x00E33000 and 0x00E37000), and every level opens its own display settings files:
// in the safe house "data/datafile/shader_settings/safehouse.csv" plus _medical, _security and _basement;
// in Royal Flush Plaza royal_flush_mall, _roysmart, _utility and _stores, with none of the safe house's left.
// The level is what most of those names start with ("safehouse", "royal_flush"); "" if none are found.
static std::string ApLevelFromNames(const std::string& memory) {
    static const char kMarker[] = "shader_settings/";
    std::vector<std::string> names;
    for (size_t at = memory.find(kMarker); at != std::string::npos; at = memory.find(kMarker, at + 1)) {
        size_t end = at + sizeof(kMarker) - 1;
        const size_t begin = end;
        while (end < memory.size() && end - begin < 48 && ((memory[end] >= 'a' && memory[end] <= 'z') || (memory[end] >= '0' && memory[end] <= '9') || memory[end] == '_'))
            ++end;
        if (end > begin && memory.compare(end, 4, ".csv") == 0)
            names.push_back(memory.substr(begin, end - begin));
    }
    // Two or more safe house names mean the safe house (it opens four: safehouse, _medical, _security and
    // _basement). Right after a load the table can still hold the last level's names as well (seen 2026-12-12:
    // a naked trap went off in the safe house while this said "royal_flush"), and a trap that waits a little
    // too long is far better than one that goes off during a Katey hand-over. One stray name is not enough.
    size_t safe_house_names = 0;
    for (const std::string& name : names)
        if (name.compare(0, 9, "safehouse") == 0)
            ++safe_house_names;
    if (safe_house_names >= 2)
        return "safehouse";
    // The biggest group of names that share their first word wins; the level is what that whole group shares.
    std::string best;
    size_t best_count = 0;
    for (const std::string& name : names) {
        const std::string word = name.substr(0, name.find('_'));
        std::string shared;
        size_t count = 0;
        for (const std::string& other : names) {
            if (other.substr(0, other.find('_')) != word)
                continue;
            if (count++ == 0) {
                shared = other;
                continue;
            }
            size_t same = 0;
            while (same < shared.size() && same < other.size() && shared[same] == other[same])
                ++same;
            shared.resize(same);
        }
        while (!shared.empty() && shared.back() == '_')
            shared.pop_back();
        if (count > best_count) {
            best_count = count;
            best = shared;
        }
    }
    return best;
}

static std::string g_ap_level;
static DWORD g_ap_level_read_at;

static const std::string& ApCurrentLevel() {
    const DWORD now = GetTickCount();
    if (g_ap_level_read_at != 0 && now - g_ap_level_read_at < 2000)
        return g_ap_level;
    g_ap_level_read_at = now != 0 ? now : 1;

    std::string memory;
    uint32_t value = 0;
    if (SafeRead32(0x00E30000, &value)) {
        memory.reserve(0x8000);
        for (uintptr_t address = 0x00E30000; address < 0x00E38000; address += 4) {
            if (!SafeRead32(address, &value))
                value = 0;
            memory.append(reinterpret_cast<const char*>(&value), 4);
        }
    }
    const std::string level = ApLevelFromNames(memory);
    if (level != g_ap_level) {
        std::string seen;
        for (size_t at = memory.find("shader_settings/"); at != std::string::npos && seen.size() < 400; at = memory.find("shader_settings/", at + 1))
        {
            const size_t end = memory.find(".csv", at);
            const size_t length = end == std::string::npos || end - at - 16 > 40 ? 24 : end - at - 16;
            seen += " " + memory.substr(at + 16, length);
        }
        Log("AP: level is now \"%s\" (files:%s)", level.c_str(), seen.c_str());
        g_ap_level = level;
    }
    return g_ap_level;
}

static bool ApInSafeHouse() {
    return ApCurrentLevel().compare(0, 9, "safehouse") == 0;
}


static bool ApHeavyBootsTrap();

static bool ApRunTrap(int trap) {
    // No trap goes off in the safe house: it is owed, and runs once Chuck is back outside.
    if (ApInSafeHouse())
        return false;
    switch (trap) {
    case kApTrapNaked:
        return ApNakedTrap();
    case kApTrapWrongNumber:
        return ApFireScriptNode("AP_OnCall");
    case kApTrapAmbush:
        return ApAmbushTrap();
    case kApTrapHeavyBoots:
        return ApHeavyBootsTrap();
    default:
        return true;
    }
}

static const int kApOwedTraps[] = { kApTrapNaked, kApTrapWrongNumber, kApTrapAmbush, kApTrapHeavyBoots };

static std::string ApOwedKey(int trap) {
    // The naked trap keeps the key it had in earlier builds, so nothing already owed is forgotten.
    return trap == kApTrapNaked ? "naked_owed" : "trap_owed_" + std::to_string(trap);
}

// Hands one item to the player. Returns false if it could not be done right now (it is tried again).
static bool ApApplyItem(const ApItem& item, uintptr_t stats) {
    uint32_t result = 0;

    switch (item.kind) {
    case kApItemMoney: {
        const uint32_t arguments[3] = { static_cast<uint32_t>(item.value), 0, 0 };
        return CallOnMainThread(g_exe_start + kChangeMoneyFunction, static_cast<uint32_t>(stats), 0, arguments, 3, &result);
    }
    case kApItemPP: {
        const uint32_t arguments[4] = { static_cast<uint32_t>(item.value), 0xC20, 1, 0 };
        return CallOnMainThread(g_exe_start + kAwardPPFunction, static_cast<uint32_t>(stats), 0, arguments, 4, &result);
    }
    case kApItemZombrex: {
        const uint32_t arguments[2] = { static_cast<uint32_t>(kApZombrexKeyItem), 0 };
        InterlockedExchange(&g_ap_self_giving, 1);
        const bool done = CallOnMainThread(g_exe_start + kGiveKeyItemFunction, static_cast<uint32_t>(stats), 0, arguments, 2, &result);
        InterlockedExchange(&g_ap_self_giving, 0);
        return done;
    }
    case kApItemKey: {
        // A key item, handed over with the game's own routine, the same way as Zombrex (value = the key's id).
        // NOT YET SEEN IN GAME for anything but Zombrex.
        const uint32_t arguments[2] = { static_cast<uint32_t>(item.value), 0 };
        InterlockedExchange(&g_ap_self_giving, 1);
        const bool done = CallOnMainThread(g_exe_start + kGiveKeyItemFunction, static_cast<uint32_t>(stats), 0, arguments, 2, &result);
        InterlockedExchange(&g_ap_self_giving, 0);
        return done;
    }
    case kApItemCaseGate: {
        // A named gate ("Case 3 Missions", seeds before 2026-12-13) opens its own case. The progressive gate
        // (value 0) opens the lowest case still closed, whichever copy it is.
        int number = item.value;
        if (number == 0) {
            for (int candidate = 2; candidate <= kApLastCase; ++candidate) {
                if (ApStateGet("gate_" + std::to_string(candidate)) == 0) {
                    number = candidate;
                    break;
                }
            }
        }
        g_ap_last_gate_opened = number;
        if (number != 0)
            ApStateSet("gate_" + std::to_string(number), 1);  // ApGateHoldsClock lets the clock run again
        return true;
    }
    case kApItemComboCard:
    case kApItemMove: {
        // Given to Chuck now, and recorded in the state file ("card_<n>" or "move_<n>") because with the items
        // options on the plugin, not the save, decides what he has (see ApHoldCardsAndMoves).
        const bool card = item.kind == kApItemComboCard;
        ApHoldCardsAndMoves(stats);   // notes what he already had first, if this is the very first look
        // Recorded either way: the hold above gives him what the state file says on every tick, so one that cannot
        // be given right now arrives later instead of holding up every item behind it.
        if (!ApGiveCardOrMove(stats, card, item.value))
            Log("AP: %s %d not given yet; it will follow", card ? "combo card" : "move", item.value);
        ApStateSet(std::string(card ? "card_" : "move_") + std::to_string(item.value), 1);
        return true;
    }
    case kApItemUpgrade: {
        // One more of a stat, up to the game's limit for it (proven 2026-11-16 for all five: a plain count in the
        // stats block, in effect at once and saved with the game).
        const uint32_t cap = ApStatCap(item.value);
        uint32_t have = 0;
        if (cap == 0 || !ApReadStat(stats, item.value, &have))
            return false;   // not a sane count: the stats block is not ready, try again later
        if (!g_ap_option_level_stats) {
            // The plugin holds the stats: count this one, and let the holding routine write the new total.
            ApHoldStats(stats);   // notes the starting values first, if this is the very first look at them
            const std::string key = ApStatKey("up", item.value);
            ApStateSet(key, ApStateGet(key) + 1);
            ApHoldStats(stats);
        }
        else if (have < cap) {
            SafeWrite32(stats + item.value, have + 1);
            if (item.value == kStatsHealthBlocks)
                ApRefreshHealthBar(stats);
        }
        else
            Log("AP: %s: already at the game's limit of %u", item.name, cap);

        if (item.value == kStatsHealthBlocks) {
            // As in the unmodified game, a new block fills Chuck's health right up (each block is 100 health).
            // A dead Chuck (health 0) is left alone.
            uint32_t bits = 0, blocks = 0;
            if (SafeRead32(stats + kStatsHealthBlocks, &blocks) && blocks <= cap &&
                SafeRead32(stats + kStatsHealth, &bits) && BitsToFloat(bits) > 0.0f) {
                const float full = static_cast<float>(blocks) * 100.0f;
                uint32_t new_bits = 0;
                memcpy(&new_bits, &full, sizeof(new_bits));
                SafeWrite32(stats + kStatsHealth, new_bits);
            }
        }
        return true;
    }
    case kApItemTrap:
        // A trap never holds up the items behind it. One that cannot run right now is owed, and tried again later.
        if (!ApRunTrap(item.value))
            ApStateSet(ApOwedKey(item.value), ApStateGet(ApOwedKey(item.value)) + 1);
        return true;
    default:
        return true;
    }
}

static std::string ApItemMessage(const ApItem* item, const std::string& name, const std::string& sender) {
    if (item != nullptr && item->kind == kApItemCaseGate && item->value == 0) {
        const std::string opened = g_ap_last_gate_opened != 0 ? "Case " + std::to_string(g_ap_last_gate_opened) + " Missions"
                                                              : "Progressive Case Gate (every case is open already)";
        return sender.empty() ? opened : opened + " from " + sender;
    }
    if (item != nullptr && item->kind == kApItemTrap) {
        return sender.empty() ? name + "!" : sender + " sent a " + name + "!";
    }
    return sender.empty() ? name : name + " from " + sender;
}

struct ApReceivedItem {
    long long index;
    std::string name;
    std::string sender;
};

// Reads the items file: seed, options, and the list of received items.
static bool ApReadItemsFile(std::vector<ApReceivedItem>& items) {
    std::string contents;
    if (!ApReadWholeFile(PathInGameDir(L"dr2_ap_items.txt"), contents))
        return false;

    for (const std::string& line : ApSplitLines(contents)) {
        if (line.compare(0, 5, "seed ") == 0) {
            ApUseSeed(line.substr(5));
        }
        else if (line.compare(0, 7, "option ") == 0) {
            const size_t space = line.find(' ', 7);
            if (space == std::string::npos)
                continue;
            const std::string key = line.substr(7, space - 7);
            const std::string value = line.substr(space + 1);

            if (key == "kill_milestones")
                g_ap_option_kills = atoi(value.c_str());
            else if (key == "level_checks")
                g_ap_option_levels = atoi(value.c_str());
            else if (key == "zombrex_checks")
                g_ap_option_zombrex = atoi(value.c_str());
            else if (key == "psychopaths")
                g_ap_option_psychopaths = value == "on";
            else if (key == "survivors")
                g_ap_option_survivors = value == "on";
            else if (key == "timer_mode")
                g_ap_option_clock_rate = value == "vanilla" ? kClockRateNormal : kClockRateSlowed;   // "frozen" is not built: slowed
            else if (key == "spray_checks")
                g_ap_option_sprays = atoi(value.c_str());
            else if (key == "gift_boxes")
                g_ap_option_boxes = atoi(value.c_str());
            else if (key == "box_prices")
                ApSetBoxPrices(value);
            else if (key == "katey_gifts")
                g_ap_option_gifts = value == "on";
            else if (key == "movie_posters")
                g_ap_option_posters = value == "on";
            else if (key == "collectible_gates")
                ApSetCollectibleGates(value);
            else if (key == "area_keys")
                g_ap_option_area_keys = value == "on";
            else if (key == "case_gates")
                g_ap_option_case_gates = value == "on";
            else if (key == "cases_never_expire")
                g_ap_option_cases_full = value == "on";
            else if (key == "combo_cards_as_items")
                g_ap_option_cards_items = value == "on";
            else if (key == "moves_as_items")
                g_ap_option_moves_items = value == "on";
            else if (key == "second_clock")
                g_ap_option_second_clock = value == "on";
            else if (key == "survivors_never_expire")
                g_ap_option_survivors_full = value == "on";
            else if (key == "level_up_stats")
                g_ap_option_level_stats = value == "on";
        }
        else if (line.compare(0, 6, "tally ") == 0) {
            continue;
        }
        else {
            const size_t first = line.find('|');
            const size_t second = first == std::string::npos ? std::string::npos : line.find('|', first + 1);
            if (second == std::string::npos)
                continue;

            ApReceivedItem item;
            item.index = _strtoi64(line.c_str(), nullptr, 10);
            item.name = line.substr(first + 1, second - first - 1);
            item.sender = line.substr(second + 1);
            if (item.index > 0)
                items.push_back(item);
        }
    }
    return true;
}

// True while the client is alive: it touches the items file every second.
static bool ApItemsFileIsFresh() {
    WIN32_FILE_ATTRIBUTE_DATA data;
    if (!GetFileAttributesExW(PathInGameDir(L"dr2_ap_items.txt").c_str(), GetFileExInfoStandard, &data))
        return false;

    if (g_ap_hold_until != 0 && static_cast<int32_t>(g_ap_hold_until - GetTickCount()) > 0)
        return true;

    FILETIME now;
    GetSystemTimeAsFileTime(&now);
    ULARGE_INTEGER written, current;
    written.LowPart = data.ftLastWriteTime.dwLowDateTime;
    written.HighPart = data.ftLastWriteTime.dwHighDateTime;
    current.LowPart = now.dwLowDateTime;
    current.HighPart = now.dwHighDateTime;

    // File times count in units of 100 nanoseconds.
    return current.QuadPart < written.QuadPart || current.QuadPart - written.QuadPart < 15ULL * 10000000ULL;
}

static void ApHandOutItems(const std::vector<ApReceivedItem>& items, uintptr_t stats) {
    long long applied = ApStateGet("ap_index");

    // After "regive <n>": the last n items again, without traps or case gates.
    if (g_ap_regive_count > 0) {
        int given = 0;
        for (const ApReceivedItem& received : items) {
            if (received.index > applied || received.index <= applied - g_ap_regive_count)
                continue;
            const ApItem* const item = ApFindItem(received.name);
            // Traps are not repeated. Case gates, cards and moves live in the state file, not the save, so there
            // is nothing to give again. Stat upgrades are the same while the plugin holds the stats (handing one
            // out again would count it twice); with level-up stats on they are in the save and are given again.
            const bool kept_outside_the_save = item != nullptr && (item->kind == kApItemCaseGate || item->kind == kApItemUnlock || item->kind == kApItemAreaKey || item->kind == kApItemComboCard ||
                item->kind == kApItemMove || (item->kind == kApItemUpgrade && !g_ap_option_level_stats));
            if (item != nullptr && item->kind != kApItemTrap && !kept_outside_the_save && ApApplyItem(*item, stats))
                ++given;
        }
        Log("AP: handed out %d of the last %d item(s) again", given, g_ap_regive_count);
        ApToast("Archipelago", std::to_string(given) + " item(s) handed out again");
        g_ap_regive_count = 0;
    }

    int pending = 0;
    for (const ApReceivedItem& received : items) {
        if (received.index > applied)
            ++pending;
    }
    if (pending == 0)
        return;

    int handed = 0;
    for (const ApReceivedItem& received : items) {
        if (received.index <= applied)
            continue;

        const ApItem* const item = ApFindItem(received.name);
        if (item == nullptr) {
            Log("AP: item %d \"%s\" is not known to this plugin version; skipped", static_cast<int>(received.index), received.name.c_str());
        }
        else if (!ApApplyItem(*item, stats)) {
            Log("AP: item %d \"%s\" could not be handed out right now; it will be tried again", static_cast<int>(received.index), received.name.c_str());
            break;
        }
        else {
            Log("AP: ITEM %d %s%s%s", static_cast<int>(received.index), received.name.c_str(), received.sender.empty() ? "" : " from ", received.sender.c_str());
        }

        applied = received.index;
        ApStateSet("ap_index", applied);
        ++handed;

        // A few at a time get a message box each; a pile gets one box for the lot.
        if (pending <= 3)
            ApToast(item != nullptr && item->kind == kApItemTrap ? "Trap" : "Item received", ApItemMessage(item, received.name, received.sender),
                    item == nullptr ? kToastNormal : item->kind == kApItemCaseGate ? kToastCaseGate : item->progression != 0 ? kToastProgression : kToastNormal);
    }

    if (pending > 3 && handed > 0)
        ApToast("Archipelago", std::to_string(handed) + " items received");
}

static void ApDoDeathLink(uintptr_t stats) {
    g_ap_deathlink_pending = false;
    // The death this causes is not sent back out. Chuck only dies at his next hit or landing, which can be a
    // while, so the wait is ten minutes; it ends early when the death is seen or a save is loaded.
    g_ap_ignore_death_until = GetTickCount() + 600000;
    if (g_ap_ignore_death_until == 0)
        g_ap_ignore_death_until = 1;

    // Health to zero. The game notices at Chuck's next hit or landing.
    SafeWrite32(stats + kStatsHealth, FloatToBits(0.0f));
    Log("AP: DeathLink received: %s", g_ap_deathlink_text.c_str());
    ApToast("DeathLink", g_ap_deathlink_text);
}

// ---------------------------------------------------------------- research: the game's own debug text
// The engine has a printf-style debug print routine (Off the Record's community patch hooks its copy). "printlog
// <address> [word]" hooks the first instruction of such a routine and writes every text it is handed to the log, with
// its values filled in; with a word, only texts that contain it. "printlog off" stops. The address is found in game
// with "find", "refs" and "disasm". Research only: nothing here runs until the command is given.
static SafetyHookMid g_ap_print_hook;
static bool g_ap_print_hooked;
static char g_ap_print_word[32];
static char g_ap_print_ring[128][240];
static size_t g_ap_print_head, g_ap_print_tail;
static volatile LONG g_ap_print_lock;
static long g_ap_print_dropped;

// Text at a game address: printable characters only (line ends and tabs become spaces), 0 if it is not text.
static size_t ApReadPrintText(uint32_t address, char* out, size_t size) {
    size_t length = 0;
    if (size == 0)
        return 0;
    out[0] = '\0';
    for (uint32_t at = address; address >= 0x10000 && length + 1 < size; at += 4) {
        uint32_t four = 0;
        if (!SafeRead32(at, &four))
            break;
        bool ended = false;
        for (int i = 0; i < 4 && length + 1 < size; ++i) {
            const unsigned char c = static_cast<unsigned char>(four >> (8 * i));
            if (c == 0 || !((c >= 0x20 && c < 0x7F) || c == '\n' || c == '\r' || c == '\t')) {
                ended = true;
                break;
            }
            out[length++] = c < 0x20 ? ' ' : static_cast<char>(c);
        }
        if (ended)
            break;
    }
    out[length] = '\0';
    return length;
}

// Fills a printf-style text with the values that followed it on the stack. Only the common conversions; a text
// value that cannot be read shows as "?". Never passes the game's own format on to the C library.
static void ApFormatPrint(const char* format, const uint32_t* values, size_t value_count, char* out, size_t size) {
    size_t length = 0, used = 0;
    const auto put = [&](const char* text) {
        for (; *text != '\0' && length + 1 < size; ++text)
            out[length++] = *text;
    };
    const auto next = [&]() -> uint32_t { return used < value_count ? values[used++] : 0; };
    for (const char* c = format; *c != '\0' && length + 1 < size; ++c) {
        if (*c != '%') {
            out[length++] = *c;
            continue;
        }
        ++c;
        while (*c == '-' || *c == '+' || *c == ' ' || *c == '#' || *c == '.' || (*c >= '0' && *c <= '9'))
            ++c;
        bool wide = false;
        if (c[0] == 'l' && c[1] == 'l') { wide = true; c += 2; }
        else if (c[0] == 'I' && c[1] == '6' && c[2] == '4') { wide = true; c += 3; }
        else if (*c == 'l' || *c == 'h') ++c;
        char piece[96];
        switch (*c) {
        case '%': put("%"); break;
        case 'd': case 'i': {
            const uint32_t low = next();
            if (wide) snprintf(piece, sizeof(piece), "%lld", static_cast<long long>((static_cast<unsigned long long>(next()) << 32) | low));
            else snprintf(piece, sizeof(piece), "%d", static_cast<int>(low));
            put(piece); break;
        }
        case 'u': snprintf(piece, sizeof(piece), "%u", next()); if (wide) next(); put(piece); break;
        case 'x': case 'X': case 'p': snprintf(piece, sizeof(piece), "%X", next()); if (wide) next(); put(piece); break;
        case 'c': piece[0] = static_cast<char>(next() & 0x7F); piece[1] = '\0'; put(piece[0] >= 0x20 ? piece : "?"); break;
        case 'f': case 'g': case 'e': case 'F': case 'G': case 'E': {
            const uint32_t low = next(), high = next();
            const unsigned long long bits = (static_cast<unsigned long long>(high) << 32) | low;
            double number = 0;
            memcpy(&number, &bits, sizeof(number));
            snprintf(piece, sizeof(piece), "%g", number);
            put(piece); break;
        }
        case 's':
            put(ApReadPrintText(next(), piece, sizeof(piece)) != 0 ? piece : "?"); break;
        case '\0': --c; break;
        default: put("%?"); break;
        }
    }
    out[length] = '\0';
}

// At the routine's first instruction: [esp] is the return address, the arguments follow. The text is the first of
// the first four arguments that points at text (the engine's routine takes an id and a level first).
static void ApOnPrint(SafetyHookContext& context) {
    uint32_t values[12] = {};
    for (int i = 0; i < 12; ++i)
        SafeRead32(context.esp + 4 + 4 * i, &values[i]);
    char format[200], text[240];
    int at = -1;
    for (int i = 0; i < 4 && at < 0; ++i)
        if (ApReadPrintText(values[i], format, sizeof(format)) >= 3)
            at = i;
    if (at < 0)
        return;
    ApFormatPrint(format, values + at + 1, 12 - at - 1, text, sizeof(text));
    if (g_ap_print_word[0] != '\0') {
        char lower[240];
        size_t n = 0;
        for (; text[n] != '\0'; ++n)
            lower[n] = static_cast<char>(text[n] >= 'A' && text[n] <= 'Z' ? text[n] + 32 : text[n]);
        lower[n] = '\0';
        if (strstr(lower, g_ap_print_word) == nullptr)
            return;
    }
    while (InterlockedExchange(&g_ap_print_lock, 1) != 0)
        YieldProcessor();
    const size_t next = (g_ap_print_head + 1) % 128;
    const size_t last = (g_ap_print_head + 127) % 128;
    // The same text again, straight after, is kept once.
    const bool repeat = g_ap_print_head != g_ap_print_tail && strcmp(g_ap_print_ring[last], text) == 0;
    if (!repeat && next == g_ap_print_tail)
        ++g_ap_print_dropped;
    else if (!repeat) {
        snprintf(g_ap_print_ring[g_ap_print_head], sizeof(g_ap_print_ring[0]), "%s", text);
        g_ap_print_head = next;
    }
    InterlockedExchange(&g_ap_print_lock, 0);
}

// Writes what the hook collected to the log; called from the plugin's own thread.
static void ApFlushPrintLog() {
    if (!g_ap_print_hooked)
        return;
    for (int written = 0; written < 64; ++written) {
        char text[240];
        while (InterlockedExchange(&g_ap_print_lock, 1) != 0)
            YieldProcessor();
        const bool available = g_ap_print_tail != g_ap_print_head;
        if (available) {
            memcpy(text, g_ap_print_ring[g_ap_print_tail], sizeof(text));
            g_ap_print_tail = (g_ap_print_tail + 1) % 128;
        }
        const long dropped = available ? 0 : g_ap_print_dropped;
        if (!available)
            g_ap_print_dropped = 0;
        InterlockedExchange(&g_ap_print_lock, 0);
        if (!available) {
            if (dropped > 0)
                Log("game: (%ld more texts were not kept)", dropped);
            return;
        }
        Log("game: %s", text);
    }
}

static void ApPrintLogOff() {
    if (g_ap_print_hooked)
        g_ap_print_hook.reset();
    g_ap_print_hooked = false;
}

static void ApPrintLogCommand(const char* arguments) {
    while (*arguments == ' ')
        ++arguments;
    ApPrintLogOff();
    if (*arguments == '\0' || strcmp(arguments, "off") == 0) {
        Log("printlog: off");
        return;
    }
    char* end = nullptr;
    const uintptr_t address = static_cast<uintptr_t>(strtoul(arguments, &end, 16));
    if (!IsInExe(address)) {
        Log("printlog: 0x%08X is not in the game's code", static_cast<unsigned int>(address));
        return;
    }
    while (*end == ' ')
        ++end;
    size_t n = 0;
    for (; end[n] != '\0' && n + 1 < sizeof(g_ap_print_word); ++n)
        g_ap_print_word[n] = static_cast<char>(end[n] >= 'A' && end[n] <= 'Z' ? end[n] + 32 : end[n]);
    g_ap_print_word[n] = '\0';
    g_ap_print_head = g_ap_print_tail = 0;
    g_ap_print_dropped = 0;
    g_ap_print_hook = safetyhook::create_mid(reinterpret_cast<void*>(address), &ApOnPrint);
    g_ap_print_hooked = true;
    Log("printlog: on at 0x%08X%s%s", static_cast<unsigned int>(address), g_ap_print_word[0] ? ", only texts with " : "", g_ap_print_word);
}

// ---------------------------------------------------------------- commands from the client
// Returns true if the line was one of ours.

static bool ApHandleCommand(const char* line) {
    if (strncmp(line, "printlog", 8) == 0 && (line[8] == '\0' || line[8] == ' ')) {
        ApPrintLogCommand(line + 8);
        return true;
    }
    if (strncmp(line, "deathlink ", 10) == 0) {
        // Only while Chuck is in play: one that came while the game was at the menu or loading would kill him the
        // moment a save loads.
        if (!g_ap_was_live) {
            Log("AP: DeathLink dropped: the game is not in play (%s)", line + 10);
            return true;
        }
        g_ap_deathlink_pending = true;
        g_ap_deathlink_text = line + 10;
        return true;
    }
    if (strcmp(line, "snap") == 0 || strcmp(line, "changes") == 0) {
        // "snap": remember Chuck's stats block (0x4000 bytes from its start) and his body (0x1A000 bytes).
        // "changes": list every 4-byte value in them that differs from the last snap. For finding where the game
        // keeps something: snap, do the thing in the game, then changes.
        static std::vector<uint32_t> saved[2];
        static uint32_t saved_base[2];
        const uint32_t bases[2] = { static_cast<uint32_t>(FindPlayerStats()), ApFindPlayer() };
        const uint32_t sizes[2] = { 0x4000, 0x1A000 };
        const char* const names[2] = { "stats", "player" };
        const bool snap = strcmp(line, "snap") == 0;
        for (int which = 0; which < 2; ++which) {
            if (bases[which] == 0) {
                Log("  %s: not found", names[which]);
                continue;
            }
            if (snap) {
                saved[which].assign(sizes[which] / 4, 0);
                saved_base[which] = bases[which];
                for (uint32_t i = 0; i < sizes[which] / 4; ++i)
                    SafeRead32(bases[which] + i * 4, &saved[which][i]);
                Log("  %s at 0x%08X remembered (0x%X bytes)", names[which], bases[which], sizes[which]);
                continue;
            }
            if (saved[which].empty() || saved_base[which] != bases[which]) {
                Log("  %s: no snap of 0x%08X to compare with (it moved, or snap was not run)", names[which], bases[which]);
                continue;
            }
            int shown = 0, changed = 0;
            for (uint32_t i = 0; i < sizes[which] / 4; ++i) {
                uint32_t now_value = 0;
                if (!SafeRead32(bases[which] + i * 4, &now_value) || now_value == saved[which][i])
                    continue;
                ++changed;
                if (shown < 150) {
                    ++shown;
                    Log("  %s+0x%05X: 0x%08X -> 0x%08X (%u -> %u, float %g -> %g)", names[which], i * 4, saved[which][i], now_value,
                        saved[which][i], now_value, BitsToFloat(saved[which][i]), BitsToFloat(now_value));
                }
            }
            Log("  %s: %d value(s) changed%s", names[which], changed, changed > shown ? " (first 150 shown)" : "");
        }
        return true;
    }
    if (strncmp(line, "pp ", 3) == 0) {
        // "pp <amount>": for testing, award PP through the game's own routine, so levels are gained the real way.
        const int amount = atoi(line + 3);
        const uintptr_t stats = FindPlayerStats();
        uint32_t result = 0;
        const uint32_t arguments[4] = { static_cast<uint32_t>(amount), 0xC20, 1, 0 };
        if (amount < 1 || amount > 1000000)
            Log("  pp takes an amount from 1 to 1000000");
        else if (stats == 0 || !CallOnMainThread(g_exe_start + kAwardPPFunction, static_cast<uint32_t>(stats), 0, arguments, 4, &result))
            Log("  could not award PP right now");
        else
            Log("  %d PP awarded", amount);
        return true;
    }
    if (strncmp(line, "mission ", 8) == 0 || strncmp(line, "open ", 5) == 0) {
        // "mission <name>": one mission's state and times. "open <name>": put a mission that has not started
        // where the game will start it now (what the second clock does), to see in game whether it does.
        const bool open = line[0] == 'o';
        const char* wanted = line + (open ? 5 : 8);
        const auto found = g_ap_mission_by_name.find(wanted);
        if (found == g_ap_mission_by_name.end()) {
            Log("  no mission called %s (names are as in missions.txt; the list is rebuilt after a load)", wanted);
            return true;
        }
        const long long seconds = ApClockSeconds(GetTickCount());
        if (open)
            Log(ApOpenMissionNow(found->second, seconds) ? "  %s moved to start now" : "  %s was not moved (already started, or the clock is unknown)", wanted);
        uint32_t values[4] = {}, start = 0, duration = 0, display = 0, instance = 0, copy_start = 0, copy_end = 0;
        ApReadMissionValues(found->second, values);
        SafeRead32(found->second + kMissionStartTime, &start); SafeRead32(found->second + kMissionDuration, &duration);
        SafeRead32(found->second + kMissionDisplayName, &display);
        if (SafeRead32(found->second + 0x104, &instance) && instance != 0) {
            SafeRead32(instance + 0x28, &copy_start); SafeRead32(instance + kMissionInstanceEnd, &copy_end);
        }
        Log("  %s at 0x%08X: state %u (0 not started, 1 running, 2 finished, 3 closed), name text %u, clock %lld", wanted, found->second,
            values[1], display, seconds);
        Log("    definition: start %u, length %u; running copy at 0x%08X: start %u, end %u", start, duration, instance, copy_start, copy_end);
        return true;
    }
    if (strncmp(line, "card ", 5) == 0 || strncmp(line, "move ", 5) == 0) {
        // "card <0..49>" / "move <0..15>": hand one to Chuck now, by its number in Tables.h (no multiworld needed).
        const uintptr_t stats = FindPlayerStats();
        const bool card = line[0] == 'c';
        const int number = atoi(line + 5);
        Log(ApGiveCardOrMove(stats, card, number) ? "  %s %d given" : "  %s %d could not be given (no such number, or the stats block is not as expected)",
            card ? "card" : "move", number);
        return true;
    }
    if (strncmp(line, "key ", 4) == 0) {
        // "key <id>": hand Chuck a key item by the game's own id (85022 sports car, 85023 SUV, 85024 chopper,
        // 85019 maintenance room). For testing the routine on keys other than Zombrex.
        const uintptr_t stats = FindPlayerStats();
        const uint32_t arguments[2] = { static_cast<uint32_t>(atoi(line + 4)), 0 };
        uint32_t result = 0;
        InterlockedExchange(&g_ap_self_giving, 1);
        const bool done = stats != 0 && arguments[0] >= 85000 && arguments[0] < 85100
            && CallOnMainThread(g_exe_start + kGiveKeyItemFunction, static_cast<uint32_t>(stats), 0, arguments, 2, &result);
        InterlockedExchange(&g_ap_self_giving, 0);
        Log(done ? "  key item %u given" : "  key item %u could not be given", arguments[0]);
        return true;
    }
    if (strcmp(line, "timers") == 0) {
        // Every running mission with its start time, length and what is left on the clock's reckoning.
        const long long seconds = ApClockSeconds(GetTickCount());
        Log("timers: clock %lld, full timers cases %s, survivors %s", seconds, g_ap_option_cases_full ? "on" : "off", g_ap_option_survivors_full ? "on" : "off");
        for (const ApWatchedMission& mission : g_ap_watched_missions) {
            uint32_t values[4], start = 0, duration = 0;
            if (!ApReadMissionValues(mission.definition, values) || values[1] != 1)
                continue;
            SafeRead32(mission.definition + kMissionStartTime, &start);
            SafeRead32(mission.definition + kMissionDuration, &duration);
            char name[40] = "?";
            ReadTextAt(mission.definition + 0x1C, name, sizeof(name));
            uint32_t display = 0;
            SafeRead32(mission.definition + kMissionDisplayName, &display);
            uint32_t instance = 0, end = 0;
            if (SafeRead32(mission.definition + 0x104, &instance) && instance != 0)
                SafeRead32(instance + kMissionInstanceEnd, &end);
            Log("    %s at 0x%08X: name text %u, start %u, length %u, real end %u, really left %lld", name, mission.definition, display,
                start, duration, end, static_cast<long long>(end) - seconds);
        }
        Log("done");
        return true;
    }
    if (strncmp(line, "gate ", 5) == 0) {
        // "gate <case> <0|1>": for testing, pretend a case's gate item has or has not arrived.
        int number = 0, owned = 0;
        if (sscanf(line + 5, "%d %d", &number, &owned) == 2 && number >= 2 && number <= 7) {
            ApStateSet("gate_" + std::to_string(number), owned != 0 ? 1 : 0);
            Log("  Case %d gate item: %s", number, owned != 0 ? "received" : "not received");
        }
        else
            Log("  gate takes a case number from 2 to 7 and 0 or 1");
        return true;
    }
    if (strcmp(line, "clock") == 0 || strncmp(line, "clock ", 6) == 0) {
        // "clock": what the game's clock reads. "clock <day> <hour> <minute>": set it (day 0 is the first day).
        const long long seconds = ApClockSeconds(GetTickCount());
        if (seconds < 0) {
            Log("  the game's clock was not found");
            return true;
        }
        unsigned day = 0, hour = 0, minute = 0;
        if (sscanf(line + 5, "%u %u %u", &day, &hour, &minute) == 3 && day <= 6 && hour <= 23 && minute <= 59) {
            InterlockedExchange(&g_ap_clock_wall, -1);   // set by hand: not a jump to undo
            SafeWrite32(g_ap_clock + 0x14, day); SafeWrite32(g_ap_clock + 0x18, hour);
            SafeWrite32(g_ap_clock + 0x1C, minute); SafeWrite32(g_ap_clock + 0x20, 0);
            Log("  clock set to day %u, %02u:%02u", day, hour, minute);
            return true;
        }
        uint32_t rate = 0;
        SafeRead32(g_exe_start + kClockRateOffset, &rate);
        Log("  clock at 0x%08X: day %lld, %02lld:%02lld:%02lld (%lld seconds), speed %u, case gates %s, holding for case %d",
            g_ap_clock, seconds / 86400, seconds / 3600 % 24, seconds / 60 % 60, seconds % 60, seconds, rate,
            g_ap_option_case_gates ? "on" : "off", g_ap_held_case);
        Log("    full timers: cases %s, survivors %s", g_ap_option_cases_full ? "on" : "off", g_ap_option_survivors_full ? "on" : "off");
        Log("    second clock %s, running for case %d, at %lld", g_ap_option_second_clock ? "on" : "off", g_ap_band_case, g_ap_band_clock);
        for (const auto& entry : kApCaseDeadlines)
            Log("    %s runs out at %lld: state %d", entry.name, entry.deadline, ApMissionState(entry.mission));
        for (const auto& gate : kApCaseStarts)
            Log("    Case %d starts at %lld: gate item %s", gate.number, gate.start,
                ApStateGet("gate_" + std::to_string(gate.number)) != 0 ? "received" : "not received");
        return true;
    }
    if (strncmp(line, "found ", 6) == 0) {
        ApToast("Archipelago", line + 6);
        return true;
    }
    if (strncmp(line, "warp ", 5) == 0) {
        g_ap_warp_asked_at = GetTickCount();
        InterlockedExchange(&g_ap_warp_wanted, atoi(line + 5));
        return true;
    }
    if (strncmp(line, "sendcheck ", 10) == 0) {
        if (g_ap_seed.empty())   // the plugin has just started and has not read the seed yet: send it once it has
            g_ap_sendcheck_waiting.push_back(line + 10);
        else
            ApSendLine(line + 10);
        return true;
    }
    if (strncmp(line, "regive ", 7) == 0) {
        g_ap_regive_count = atoi(line + 7);
        return true;
    }
    if (strncmp(line, "aphold ", 7) == 0) {
        // Test aid: act as if the client were running for this many seconds.
        g_ap_hold_until = GetTickCount() + static_cast<DWORD>(atoi(line + 7)) * 1000;
        Log("AP: treating the items file as fresh for %d second(s)", atoi(line + 7));
        return true;
    }
    if (strncmp(line, "fire ", 5) == 0) {
        Log(ApFireScriptNode(line + 5) ? "fired" : "could not fire");
        return true;
    }
    if (strncmp(line, "node ", 5) == 0) {
        // Research: where a named script part is, and the 64 values it starts with.
        const uint32_t node = ApFindScriptNode(line + 5);
        for (uint32_t offset = 0; node != 0 && offset < 0x100; offset += 4) {
            uint32_t value = 0;
            if (SafeRead32(node + offset, &value) && value != 0)
                Log("  +0x%02X = %d (hex 0x%08X, float %g)", offset, static_cast<int>(value), value, BitsToFloat(value));
        }
        return true;
    }
    if (strcmp(line, "missionwatch on") == 0 || strcmp(line, "missionwatch off") == 0) {
        g_ap_mission_watch = strcmp(line, "missionwatch on") == 0;
        Log("mission watch %s", g_ap_mission_watch ? "on" : "off");
        return true;
    }
    if (strcmp(line, "missions") == 0) {
        ApListMissions();
        return true;
    }
    if (strcmp(line, "horde") == 0 || strcmp(line, "looters") == 0 || strcmp(line, "mercs") == 0) {
        const bool done = strcmp(line, "horde") == 0 ? ApHordeTrap() : strcmp(line, "looters") == 0 ? ApLooterTrap() : ApMercenaryTrap();
        Log(done ? "spawned" : "could not spawn");
        return true;
    }
    if (strncmp(line, "pattern ", 8) == 0) {
        // Research: find a run of bytes in the game's own code as it sits in memory, e.g. "pattern 01 51 20 01 41 1C".
        // Used to locate a routine that someone else has described by its bytes (a cheat table, a forum post).
        unsigned char wanted[32];
        size_t length = 0;
        for (const char* at = line + 8; *at != 0 && length < sizeof(wanted);) {
            char* end = nullptr;
            const unsigned long value = strtoul(at, &end, 16);
            if (end == at || value > 0xFF)
                break;
            wanted[length++] = static_cast<unsigned char>(value);
            at = end;
        }
        if (length < 4) {
            Log("  give at least four bytes, in hex, separated by spaces");
            return true;
        }

        int found = 0;
        unsigned char block[0x1000 + sizeof(wanted)];
        for (uintptr_t page = g_exe_start; page < g_exe_end && found < 16; page += 0x1000) {
            const size_t available = SafeCopy(page, block, sizeof(block));
            for (size_t i = 0; i + length <= available && i < 0x1000 && found < 16; ++i) {
                if (block[i] == wanted[0] && memcmp(block + i, wanted, length) == 0) {
                    Log("  found at 0x%08X [exe+0x%X]", static_cast<unsigned int>(page + i), static_cast<unsigned int>(page + i - g_exe_start));
                    ++found;
                }
            }
        }
        Log("  %d place(s)%s", found, found == 16 ? " (stopped at 16)" : "");
        return true;
    }
    if (strncmp(line, "slots", 5) == 0 && (line[5] == 0 || line[5] == ' ')) {
        // Research: Chuck's upgrade counts in the stats block, as a cheat table for another build of the game
        // gives them: +0x54 attack (most 7), +0x58 speed (3), +0x5C health blocks (12), +0x60 item slots (12),
        // +0x64 throwing distance (5). "slots" shows them; "slots health 6" writes one. Not yet proven on this build.
        static const struct { const char* name; uint32_t offset; uint32_t most; } kSlots[] = {
            { "attack", 0x54, 7 }, { "speed", 0x58, 3 }, { "health", 0x5C, 12 }, { "items", 0x60, 12 }, { "throw", 0x64, 5 } };
        const uintptr_t stats = FindPlayerStats();
        if (stats == 0) {
            Log("  the player's stats were not found");
            return true;
        }
        for (const auto& slot : kSlots) {
            // "slots <name> <number>"
            const size_t name_length = strlen(slot.name);
            if (line[5] != ' ' || strncmp(line + 6, slot.name, name_length) != 0 || line[6 + name_length] != ' ')
                continue;
            const int value = atoi(line + 7 + name_length);
            if (value >= 1 && static_cast<uint32_t>(value) <= slot.most) {
                SafeWrite32(stats + slot.offset, static_cast<uint32_t>(value));
                Log("  %s set to %d", slot.name, value);
            }
            else {
                Log("  %s takes 1 to %u", slot.name, slot.most);
            }
        }
        for (const auto& slot : kSlots) {
            uint32_t now = 0;
            SafeRead32(stats + slot.offset, &now);
            Log("  %-6s (+0x%02X) = %u   (most %u)", slot.name, slot.offset, now, slot.most);
        }
        return true;
    }
    if (strcmp(line, "party") == 0) {
        ApLogParty();
        return true;
    }
    if (strcmp(line, "naked") == 0) {
        Log(ApNakedTrap() ? "naked trap ran" : "naked trap could not run");
        return true;
    }
    if (strcmp(line, "ap") == 0) {
        const uintptr_t stats = FindPlayerStats();
        uint32_t level = 0, health = 0, kills = 0;
        if (stats != 0) {
            SafeRead32(stats + kStatsLevel, &level);
            SafeRead32(stats + kStatsHealth, &health);
            SafeRead32(stats + kStatsKills, &kills);
        }
        Log("AP status: %s, multiworld \"%s\", live %s, %u check(s) found, %d item(s) handed out",
            g_ap_active ? "linked" : "not linked (no client running)", g_ap_seed.c_str(), g_ap_was_live ? "yes" : "no",
            static_cast<unsigned int>(g_ap_sent.size()), static_cast<int>(ApStateGet("ap_index")));
        Log("  stats 0x%08X: level field %d, health %g, kills %u", static_cast<unsigned int>(stats), static_cast<int>(level), BitsToFloat(health), kills);
        Log("  player 0x%08X, naked outfit 0x%08X, followers %d", static_cast<unsigned int>(ApFindPlayer()),
            static_cast<unsigned int>(g_ap_naked_def), ApPartyCount());
        Log("  options: kills %d, levels %d, zombrex %d, psychopaths %s, survivors %s", g_ap_option_kills, g_ap_option_levels,
            g_ap_option_zombrex, g_ap_option_psychopaths ? "on" : "off", g_ap_option_survivors ? "on" : "off");
        return true;
    }
    return false;
}

// ---------------------------------------------------------------- once per pass of the plugin's loop

static DWORD g_ap_last_slow_tick;
static DWORD g_ap_last_owed_tick;
static DWORD g_ap_last_live_tick;

// For the client's tracker page: Chuck's five stats, as "name value" lines. The file is rewritten every two seconds
// while the game is live, so the client can tell from its age whether the game is still being played.
// A stat that reads outside the game's own limits means the stats block is not ready; nothing is written then.
static void ApWriteLive(uintptr_t stats, DWORD now) {
    if (now - g_ap_last_live_tick < 2000)
        return;
    g_ap_last_live_tick = now;

    // name, where, least, most. Speed starts at 0 on a new game; health and item slots are never 0.
    static const struct { const char* name; uintptr_t offset; uint32_t least; uint32_t most; } kLiveStats[] = {
        { "health", 0x5C, 1, 12 }, { "slots", 0x60, 1, 12 }, { "attack", 0x54, 0, 7 }, { "speed", 0x58, 0, 3 }, { "throw", 0x64, 0, 5 } };
    std::string text;
    for (const auto& stat : kLiveStats) {
        uint32_t value = 0;
        if (!SafeRead32(stats + stat.offset, &value) || value < stat.least || value > stat.most)
            return;
        text += std::string(stat.name) + " " + std::to_string(value) + "\r\n";
    }
    // Zombies killed in this save (for the Zombie Genocide goal; the client counts it).
    {
        uint32_t kills = 0;
        if (SafeRead32(stats + kStatsKills, &kills) && kills <= 10000000)
            text += "kills " + std::to_string(kills) + "\r\n";
    }
    // Where Chuck stands (x and z), from which the tracker guesses his area.
    {
        const uint32_t player = ApFindPlayer();
        uint32_t x = 0, z = 0;
        if (player != 0 && SafeRead32(player + 0x1C, &x) && SafeRead32(player + 0x24, &z)) {
            char position[64];
            snprintf(position, sizeof(position), "pos %.1f %.1f\r\n", BitsToFloat(x), BitsToFloat(z));
            text += position;
        }
    }
    if (!ApCurrentLevel().empty())
        text += "level " + ApCurrentLevel() + "\r\n";
    // Which Zombrex posters have been sprayed, by index, for the tracker's per-area lines.
    {
        std::string sprayed;
        const int count = static_cast<int>(sizeof(kApSprayPosters) / sizeof(kApSprayPosters[0]));
        for (int i = 0; i < count; ++i) {
            if (ApStateGet("spray_" + std::to_string(i)) != 0)
                sprayed += (sprayed.empty() ? "" : ",") + std::to_string(i);
        }
        text += "sprayed " + (sprayed.empty() ? std::string("-") : sprayed) + "\r\n";
    }
    // Movie posters can be used once Case 1-1 has begun; the tracker hides them until then.
    const int first_case = ApMissionState("Case1-1");
    if (first_case >= 0)
        text += std::string("posters_open ") + (first_case >= 1 ? "1" : "0") + "\r\n";
    ApWriteWholeFile(PathInGameDir(L"dr2_ap_live.txt"), text, false);
}

// Movie Poster Gate (1.1). Until it arrives, the posters' interact spots are switched off. The game builds a poster's
// spot afresh each time its area loads (ComboPosters' cMissionLevelReady parts), so the bridge mission switches them
// all off a few times after every area change ("AP_PostersOff"). Once the gate is in, the spots of posters not yet
// looked at are switched back on the same way ("AP_PosterOn_<poster>"). NOT YET SEEN IN GAME.
static std::string g_ap_posters_level = "-";   // the area the passes below are for ("-": none yet)
static DWORD g_ap_posters_since;
static int g_ap_posters_passes;
static int g_ap_posters_locked = -1;          // what the last passes did: 1 off, 0 on, -1 nothing yet

// Which collectible gates have arrived, from the items list.
static void ApNoteGates(const std::vector<ApReceivedItem>& items) {
    bool in[4] = {};
    unsigned keys = 0;
    for (const ApReceivedItem& received : items) {
        const ApItem* item = ApFindItem(received.name);
        if (item != nullptr && item->kind == kApItemUnlock && item->value >= 1 && item->value <= 3)
            in[item->value] = true;
        if (item != nullptr && item->kind == kApItemAreaKey && item->value >= 0 && item->value < 32)
            keys |= 1u << item->value;
    }
    memcpy(g_ap_gate_in, in, sizeof(in));
    g_ap_keys_in = keys;
}

static void ApHoldPosters(DWORD now) {
    if (!g_ap_gated[2] || ApMissionState("ComboPosters") != 1)
        return;
    const int locked = g_ap_gate_in[2] ? 0 : 1;
    const std::string& level = ApCurrentLevel();
    if (level != g_ap_posters_level || locked != g_ap_posters_locked) {
        if (locked != g_ap_posters_locked && g_ap_posters_locked != -1)
            Log(locked ? "AP: movie posters switched off until the Movie Poster Gate" : "AP: Movie Poster Gate in: movie posters switched on");
        g_ap_posters_level = level;
        g_ap_posters_locked = locked;
        g_ap_posters_since = now;
        g_ap_posters_passes = 0;
    }
    // Right away, then 2 and 6 seconds later: the area's own script may build the spots after Chuck arrives.
    static const DWORD kPassAt[] = { 0, 2000, 6000 };
    if (g_ap_posters_passes >= 3 || now - g_ap_posters_since < kPassAt[g_ap_posters_passes])
        return;
    ++g_ap_posters_passes;
    if (locked) {
        ApFireScriptNode("AP_PostersOff", true);
        return;
    }
    for (const ApCounterCheck& check : kApCounterChecks) {
        if (ApStateGet(std::string("used_") + check.counter) == 0)
            ApFireScriptNode((std::string("AP_PosterOn_") + (check.counter + 10)).c_str(), true);   // "AP_Poster_" is 10
    }
}

// Area keys (an option, 1.1). While a key is missing, the doors into its area are switched off ("AP_Lock_<n>") after
// every area change and every few seconds after: the game builds a level's doors afresh each time it loads. Never while Chuck is inside that area (some exits share a name with an entrance elsewhere). When a key
// arrives, its doors in the area Chuck is in are switched back on at once ("AP_Unlock_<n>"); everywhere else they
// come back by themselves the next time that area loads. NOT YET SEEN IN GAME.
static std::string g_ap_doors_level = "-";
static DWORD g_ap_doors_since;
static int g_ap_doors_passes;
static unsigned g_ap_doors_keys = ~0u;   // the keys the last look saw (~0: not looked yet)

// The prologue (the arena, then the walk out to the safe house) runs before any key can arrive, and its only way out
// of the arena is through doors into the street: nothing is locked, and nobody teleports, until Chuck has reached the
// safe house once (kept per seed).
static bool ApPrologueOver() {
    if (ApStateGet("reached_safehouse") != 0)
        return true;
    if (!ApInSafeHouse())
        return false;
    ApStateSet("reached_safehouse", 1);
    return true;
}

static void ApHoldDoors(DWORD now) {
    const bool prologue_over = ApPrologueOver();   // looked at whatever the options: the teleport goes by it too
    if (!g_ap_option_area_keys || !prologue_over)
        return;
    const std::string& level = ApCurrentLevel();
    if (level.empty())
        return;
    const int count = static_cast<int>(sizeof(kApAreaKeys) / sizeof(kApAreaKeys[0]));
    if (g_ap_doors_keys != ~0u) {
        for (int i = 0; i < count; ++i) {
            if ((g_ap_keys_in & (1u << i)) && !(g_ap_doors_keys & (1u << i))) {
                // Doors the story switches are left to it; they come back the next time their area loads.
                if (kApAreaKeys[i].unlock)
                    ApFireScriptNode(("AP_Unlock_" + std::to_string(i)).c_str(), true);
                if (kApAreaKeys[i].story_doors)
                    ApToast(kApAreaKeys[i].item, "If a door to it is still shut, go through another door and come back");
                Log("AP: %s arrived: its doors open", kApAreaKeys[i].item);
            }
        }
    }
    g_ap_doors_keys = g_ap_keys_in;
    if (level != g_ap_doors_level) {
        g_ap_doors_level = level;
        g_ap_doors_since = now;
        g_ap_doors_passes = 0;
    }
    // Right away, 2 and 6 seconds later, then every 5 seconds: the area's own script may build its doors after Chuck
    // arrives, and the story switches some of them back on by itself.
    const DWORD due = g_ap_doors_passes < 3 ? (g_ap_doors_passes == 0 ? 0 : g_ap_doors_passes == 1 ? 2000 : 6000)
                                            : 6000 + 5000 * static_cast<DWORD>(g_ap_doors_passes - 2);
    if (now - g_ap_doors_since < due)
        return;
    ++g_ap_doors_passes;
    for (int i = 0; i < count; ++i) {
        if (!(g_ap_keys_in & (1u << i)) && level.find(kApAreaKeys[i].word) == std::string::npos)
            ApFireScriptNode(("AP_Lock_" + std::to_string(i)).c_str(), true);
    }
}

// ---------------------------------------------------------------- teleport (1.1, the client's /warp)
// The client asks with "warp <n>"; it is done on the next tick, where the game is known to be live. Only from an
// ordinary area (never a boss fight, a rooftop or the TIR stage) and never with survivors following: they would be
// left behind, the reason the old Wrong Floor trap was dropped. The move is the game's own area load with one of its
// arrival points ("AP_Warp_<n>", cMissionLoadLevel). NOT YET SEEN IN GAME.
static void ApDoWarp() {
    const LONG wanted = InterlockedExchange(&g_ap_warp_wanted, -1);
    const LONG count = static_cast<LONG>(sizeof(kApWarpNames) / sizeof(kApWarpNames[0]));
    if (wanted < 0 || wanted >= count)
        return;
    if (GetTickCount() - g_ap_warp_asked_at > 5000) {   // asked at the menu or during a load: forget it
        Log("AP: teleport dropped: it was asked for too long ago");
        return;
    }
    if (!ApPrologueOver()) {
        ApToast("Teleport", "Not until you reach the safe house");
        return;
    }
    const std::string& level = ApCurrentLevel();
    bool ordinary = false;   // the exact names: a rooftop reads "fortune_exterior" or "yucatan_roof", the TIR stage "arena_stadium"
    for (const char* name : kApWarpFrom)
        ordinary = ordinary || level == name;
    if (!ordinary) {
        Log("AP: teleport refused: not from here (%s)", level.c_str());
        ApToast("Teleport", "You can't teleport from here");
        return;
    }
    if (ApPartyCount() != 0) {   // -1: could not tell, so not either
        Log("AP: teleport refused: survivors are following");
        ApToast("Teleport", "Not while survivors are following you");
        return;
    }
    if (!ApFireScriptNode(("AP_Warp_" + std::to_string(wanted)).c_str())) {
        ApToast("Teleport", "The teleport did not work");
        return;
    }
    Log("AP: teleport to %s", kApWarpNames[wanted]);
}

// ---------------------------------------------------------------- Heavy Boots trap (1.1)
// Chuck can't jump for a while. Both ends are the game's own Chuck states, run from the bridge mission:
// "AP_JumpOff" (most likely state 44, the unused partner of the story's 43 "EnableJump"; to be confirmed in game)
// and "AP_JumpOn" (43). The numbers live in the apworld, so a wrong guess is fixed there, not here.
static DWORD g_ap_heavy_boots_until;

static bool ApHeavyBootsTrap() {
    if (!ApFireScriptNode("AP_JumpOff", true))
        return false;
    g_ap_heavy_boots_until = GetTickCount() + static_cast<DWORD>(kApHeavyBootsSeconds) * 1000;
    ApStateSet("heavy_boots", 1);   // so a session that ends while they are on still gives the jump back next time
    Log("AP: heavy boots on for %d seconds", kApHeavyBootsSeconds);
    return true;
}

// Ends the heavy boots once their time is up, but never in the safe house (jumping is off there anyway).
static void ApHeavyBootsTick(DWORD now) {
    if (g_ap_heavy_boots_until == 0 && ApStateGet("heavy_boots") != 0)
        g_ap_heavy_boots_until = now != 0 ? now : 1;   // left on by an earlier session: end them now
    if (g_ap_heavy_boots_until == 0 || static_cast<LONG>(now - g_ap_heavy_boots_until) < 0 || ApInSafeHouse())
        return;
    if (ApFireScriptNode("AP_JumpOn", true)) {
        g_ap_heavy_boots_until = 0;
        ApStateSet("heavy_boots", 0);
        Log("AP: heavy boots off");
    }
}

static void ApTick() {
    ApFlushPrintLog();
    if (InterlockedExchange(&g_ap_activity, 0) != 0 && !g_ap_in_play) {
        g_ap_in_play = true;
        Log("AP: the game is being played");
    }

    // Events from the game. Without a linked multiworld they are only noted in the log.
    ApEvent event;
    while (ApPopEvent(&event)) {
        if (!g_ap_active) {
            if (event.type == kApEventSurvivor)
                Log("AP (not linked): survivor %s status %d", event.text, event.a);
            else if (event.type == kApEventDeath)
                Log("AP (not linked): death seen");
            continue;
        }

        switch (event.type) {
        case kApEventSurvivor:
            ApOnSurvivor(event.a, event.text);
            break;
        case kApEventKeyItem:
            ApOnKeyItem(event.a);
            break;
        case kApEventDeath:
            ApOnDeath(event.a);
            break;
        case kApEventLevel:
            ApOnLevel(event.a);
            break;
        case kApEventBonus:
            ApOnBonus(event.a);
            break;
        default:
            break;
        }
    }

    // The slower work runs twice a second.
    const DWORD now = GetTickCount();
    if (now - g_ap_last_slow_tick < 500)
        return;
    g_ap_last_slow_tick = now;

    const bool fresh = ApItemsFileIsFresh();
    std::vector<ApReceivedItem> items;
    const bool linked = fresh && ApReadItemsFile(items) && !g_ap_seed.empty();
    if (linked != g_ap_active) {
        g_ap_active = linked;
        InterlockedExchange(&g_ap_clock_wall, -1);
        Log(linked ? "AP: linked to the client" : "AP: the client is gone; standing by");
        if (!linked) {
            ApSetClockRate(kClockRateNormal);   // a normal playthrough keeps the normal clock
            g_ap_held_case = 0;
            // Nothing is looked at while the client is away, so a save loaded in that time would go unnoticed and
            // everything found before it (missions, script parts) would be used as if it were still there. With
            // this, live play is found afresh when the client is back: three seconds of "not live" first, which
            // forgets it all (below), exactly as after a load.
            g_ap_live_since = 0;
        }
    }
    if (!g_ap_active)
        return;
    ApRetryOutbox();
    if (!g_ap_sendcheck_waiting.empty() && !g_ap_seed.empty()) {
        for (const std::string& line : g_ap_sendcheck_waiting)
            ApSendLine(line);
        g_ap_sendcheck_waiting.clear();
    }

    const uintptr_t stats = FindPlayerStats();
    if (stats != 0)
        ApCheckKills(stats);

    // Nothing is delivered at the main menu or while a save loads. No player (the main menu) is "not live" too.
    if (stats == 0)
        g_ap_live_since = 0;
    const bool live = stats != 0 && ApGameIsLive();
    if (live != g_ap_was_live) {
        g_ap_was_live = live;
        Log(live ? "AP: the game is live" : "AP: the game is not live (menu or loading); holding deliveries");
        if (live) {
            g_ap_in_play = true;
        }
        else {
            // A load throws away and rebuilds most of what the plugin has found; forget it all.
            g_ap_watched_missions.clear();
            g_ap_mission_by_name.clear();   // old addresses: never written through after a load
            g_ap_deathlink_pending = false; // one that was still waiting must not kill Chuck after the load
            InterlockedExchange(&g_ap_player, 0);
            g_ap_party = 0;
            g_ap_hud = 0;
            g_ap_level_seen = 0;
            g_ap_posters_level = "-";
            g_ap_doors_level = "-";
            g_ap_naked_def = 0;
            g_ap_naked_search_misses = 0;
            // A DeathLink that was waiting for Chuck's death is over: the load undid it.
            if (g_ap_ignore_death_until != 0 && static_cast<int32_t>(g_ap_ignore_death_until - now) > 15000)
                g_ap_ignore_death_until = 0;
        }
    }
    if (!live || !g_ap_in_play) {
        InterlockedExchange(&g_ap_clock_wall, -1);   // a load sets the clock itself
        // A clock that was being held stays held through the menu and the load: the game's own clock would
        // otherwise run for the few seconds until play is live again, a little further past the hold every time.
        if (ApStateGet("held_case") != 0)
            ApSetClockRate(0);
        return;
    }

    ApNoteGates(items);   // collectible gates and area keys received, for the clock hold and the locks below
    ApWatchMissions();    // before the clock hold: it goes by the missions' states, and a load has just moved them all
    // The timer option, or a stopped clock while a case waits for its gate item. A single read when nothing changes.
    ApSetClockRate(ApGateHoldsClock(now) ? 0 : g_ap_option_clock_rate);
    ApRunSecondClock(now);
    ApHoldStats(stats);
    ApHoldCardsAndMoves(stats);
    ApWriteLive(stats, now);
    ApKeepTimersFull(now);
    ApReportExpiries();
    ApCheckCounters();
    ApHoldPosters(now);
    ApHoldDoors(now);
    ApDoWarp();
    ApHeavyBootsTick(now);
    ApCheckLevel(stats);

    if (g_ap_deathlink_pending)
        ApDoDeathLink(stats);
    ApRetryHealthBar(stats, now);
    ApWatchPurchases(stats, now);
    ApHandOutItems(items, stats);
    ApMoneySettled(stats, now);

    // Traps that could not run when they arrived: every ten seconds, one of each kind is tried again.
    if (now - g_ap_last_owed_tick >= 10000) {
        g_ap_last_owed_tick = now;
        for (const int trap : kApOwedTraps) {
            const std::string key = ApOwedKey(trap);
            if (ApStateGet(key) > 0 && ApRunTrap(trap))
                ApStateSet(key, ApStateGet(key) - 1);
        }
    }
}

static void ApStart() {
    g_ap_event_head = g_ap_event_tail = 0;
    g_ap_active = false;
    g_ap_in_play = false;
    g_ap_kills_known = false;
    g_ap_deathlink_pending = false;
    g_ap_regive_count = 0;
}

static void ApStop() {
    ApSetClockRate(kClockRateNormal);
}

"""The Archipelago bridge mission, which the client adds to the game's missions.txt when it sets the game up.

The mission runs for the whole game and does nothing by itself. Each part of it has a name ("AP_OnDrop", "AP_OnCall",
...) that the plugin runs on demand, and then does what the game's own missions do: make Chuck drop what he holds, ring the phone, and so on.

"""
import re

from .Data import AREA_KEYS, JUMP_OFF_STATE, JUMP_ON_STATE, RESEARCH_CHUCK_STATES, STORY_DOORS, WARP_POINTS

# Texts added to the game's text table for the Wrong Number trap (Data.GAME_TEXTS):
AP_CALLER_TEXT = 88801   # "Mr. Archipelago"
AP_CALL_LINES = [(88802, 88801),   # Mr. Archipelago: "Frank?"
                 (88803, 65167),   # Chuck: "No? This is Chuck."   (65167 is the game's own "Chuck")
                 (88804, 88801)]   # Mr. Archipelago: "My bad, wrong number."


POSTERS = ["Paddlesaw", "LaserSword", "HolyArms", "Tenderizer", "FreedomBear", "BlamBow", "SnowballCannon"]
# (event to listen for, name of the counter that records it). These used to be one small mission each, but adding 17
# missions made the game reject every existing save ("corrupt"), so they live inside the one bridge mission instead.
LISTENERS = [(f"PosterUsed_{p}", f"AP_Poster_{p}") for p in POSTERS]


def node(kind, name, props=None, children=None):
    return (kind, name, props or {}, children or [])


def write(n, depth=0):
    kind, name, props, children = n
    tab = "\t" * depth
    lines = [f"{tab}{kind} {name}", f"{tab}{{"]
    for key in sorted(props):
        lines.append(f'{tab}\t{key} = "{props[key]}"')
    for child in children:
        lines += write(child, depth + 1)
    lines += [f"{tab}}}", ""]
    return lines


def on_event(name, actions):
    return node("cMissionOnEvent", f"AP_On{name}", {"EventString": f"AP_{name}"}, actions)


# A pawnshop line for one of the vehicle keys: Item = "Key_sportscar" ... Price = "500000"
VEHICLE_KEY_PRICE = re.compile(rb'(Item = "Key_(?:sportscar|commando|chopper)"\s+Price = ")\d+(")')


def build():
    children = [
        on_event("Drop", [node("cMissionSetChuckState", "AP_DoDrop", {"ChuckState": "18"})]),
        on_event("Heal", [node("cMissionSetChuckState", "AP_DoHeal", {"ChuckState": "7"})]),
        # A high-priority call rings the transceiver like one of Stacey's (confirmed in game 2026-11-15).
        on_event("Call", [
            node("cMissionPhoneCall", "AP_DoCall", {"DeactivateOnLevelTransition": "false", "HighPriority": "true"}, [
                node("cMissionDialogue", "AP_CallText", dict(
                    [(f"Dialogue{i}", str(text)) for i, (text, _speaker) in enumerate(AP_CALL_LINES)]
                    + [(f"SpeakerID{i}", str(speaker)) for i, (_text, speaker) in enumerate(AP_CALL_LINES)])),
            ]),
        ]),
        # The spawn point is a placeholder the plugin overwrites with Chuck's position before running the part.
        # (11.5, 22.5, 33.5 and 0.75 are easy to recognise in memory.)
        on_event("Horde", [
            node("cMissionSpawnZombie", f"AP_Horde{i}", {"NumberOfZombies": "3", "Rotation": "0.75",
                                                          "SpawnPoint": "11.5,22.5,33.5", "ZombieType": kind})
            for i, kind in enumerate(["zombie_skinny", "zombie_fat", "zombie_fat_female", "zombie_skinny"], start=1)
        ]),
        on_event("Looters", [
            node("cMissionSpawnZombie", "AP_Looter1", {"NumberOfZombies": "3", "Rotation": "0.75",
                                                        "SpawnPoint": "11.5,22.5,33.5", "ZombieType": "looter"}),
        ]),
        on_event("Mercs", [
            node("cMissionSpawnZombie", "AP_Merc1", {"NumberOfZombies": "2", "Rotation": "0.75",
                                                      "SpawnPoint": "11.5,22.5,33.5", "ZombieType": "mercenary"}),
        ]),
        # Experiments (each is run by name from the plugin):
        on_event("PauseClock", [node("cMissionPauseClock", "AP_DoPauseClock")]),
        on_event("SetClock", [node("cMissionSetClock", "AP_DoSetClock", {"Time": "64800"})]),
        on_event("Gate2", [node("cMissionSendEvent", "AP_DoGate2", {"Value": "AP_Case2"})]),
    ]
    # Movie posters and Katey's gifts: when the event is heard, a half-second timer runs once. A timer counts how often
    # it has gone off, and the plugin reads that count to know the poster was examined or the gift handed over.
    for event, name in LISTENERS:
        children.append(node("cMissionOnEvent", name + "_On", {"EventString": event}, [
            node("cMissionTimer", name, {"DeltaTimeSecondsRealTime": "0.5", "TriggerXTimes": "1"}),
        ]))

    # Movie Poster Gate: the plugin runs "AP_PostersOff" after each area change until the gate arrives, then
    # "AP_PosterOn_<poster>" for each poster not looked at yet. The spots themselves belong to the game's ComboPosters.
    children.append(node("cMissionOnEvent", "AP_PostersOff", {"EventString": "AP_PostersOff"}, [
        node("cMissionDisableTriggerVolume", f"AP_PosterOff_{p}", {"TriggerName": f"PosterUsed_{p}"}) for p in POSTERS]))
    for p in POSTERS:
        children.append(node("cMissionOnEvent", f"AP_PosterOn_{p}", {"EventString": f"AP_PosterOn_{p}"}, [
            node("cMissionEnableTriggerVolume", f"AP_PosterEn_{p}", {"TriggerName": f"PosterUsed_{p}"})]))

    # Area keys (an option): the plugin runs "AP_Lock_<n>" after each area change while key n is missing (never while
    # Chuck is inside that area), and "AP_Unlock_<n>" once when it arrives. Doors are the levels' own trigger volumes.
    # Doors the story switches itself are never switched back on here (an area with only those has no AP_Unlock).
    for index, (_key, _level, _word, doors) in enumerate(AREA_KEYS.values()):
        children.append(node("cMissionOnEvent", f"AP_Lock_{index}", {"EventString": f"AP_Lock_{index}"}, [
            node("cMissionDisableTriggerVolume", f"AP_Lock{index}_{door}", {"TriggerName": door}) for door in doors]))
        ours = [door for door in doors if door not in STORY_DOORS]
        if ours:
            children.append(node("cMissionOnEvent", f"AP_Unlock_{index}", {"EventString": f"AP_Unlock_{index}"}, [
                node("cMissionEnableTriggerVolume", f"AP_Unlock{index}_{door}", {"TriggerName": door}) for door in ours]))

    # Teleport: the plugin runs "AP_Warp_<n>" when the client's /warp asks for it (and Chuck may go).
    for index, (_name, _area, level, arrival) in enumerate(WARP_POINTS):
        children.append(node("cMissionOnEvent", f"AP_Warp_{index}", {"EventString": f"AP_Warp_{index}"}, [
            node("cMissionLoadLevel", f"AP_WarpLoad_{index}", {"Level": level, "LevelSpawnPoint": arrival})]))
    # Heavy Boots trap: "AP_JumpOff" starts it and "AP_JumpOn" (the story's "EnableJump") ends it.
    children.append(node("cMissionOnEvent", "AP_JumpOff", {"EventString": "AP_JumpOff"}, [
        node("cMissionSetChuckState", "AP_JumpOffSet", {"ChuckState": str(JUMP_OFF_STATE)})]))
    children.append(node("cMissionOnEvent", "AP_JumpOn", {"EventString": "AP_JumpOn"}, [
        node("cMissionSetChuckState", "AP_JumpOnSet", {"ChuckState": str(JUMP_ON_STATE)})]))
    # Research aids for the next game session, run by hand ("fire AP_State_<n>").
    for state in RESEARCH_CHUCK_STATES:
        children.append(node("cMissionOnEvent", f"AP_State_{state}", {"EventString": f"AP_State_{state}"}, [
            node("cMissionSetChuckState", f"AP_StateSet_{state}", {"ChuckState": str(state)})]))

    mission = node("cMissionDefinition", "AP_Bridge", {
        "Duration": "1209600", "ExplicitStart": "true", "MissionType": "12", "ShowInDebugMenu": "false",
        "ShowInHUD": "false", "StartTime": "0", "WaitUntilEnd": "true"}, children)
    # Test of a mission that waits for a named event (the mechanism case gates would use): it starts, and pays $777,
    # only once "AP_Case2" has been sent. Remove before release.
    gate_test = node("cMissionDefinition", "AP_GateTest", {
        "Duration": "1209600", "ExplicitStart": "true", "MissionType": "12", "ShowInDebugMenu": "false",
        "ShowInHUD": "false", "StartTime": "0", "WaitUntilEnd": "true"}, [
        node("cMissionPrereq", "AP_GateTestPrereq", {}, [
            node("cMissionObjectiveEvent", "AP_GateTestEvent", {"EventString": "AP_Case2"}),
        ]),
        node("cMissionOnEnter", "AP_GateTestEnter", {}, [
            node("cMissionSetChuckState", "AP_GateTestMoney", {"ChuckState": "9", "Value": "777"}),
        ]),
    ])

    return "\r\n".join(write(mission) + write(gate_test)) + "\r\n"


MARKER = b"cMissionDefinition AP_Bridge"


def add_bridge(original: bytes) -> bytes:
    """The game's missions.txt with the bridge mission added and the vehicle keys taken out of the pawnshops."""
    assert MARKER not in original, "the bridge mission is already in this file"
    # The game's own missions are left as they are in shape: a save stops loading ("corrupt") when parts are added
    # to or taken from one of them (seen twice with an edit to GiftsForKatie, 2026-11-15). Changing a value is safe.
    # One value is changed here: the three vehicle keys are Archipelago items, so the four pawnshops stop selling
    # them. Price 0 is the game's own "not sold here".
    original, taken_out = VEHICLE_KEY_PRICE.subn(rb'\g<1>0\g<2>', original)
    assert taken_out == 12, f"expected the three vehicle keys in four pawnshops, found {taken_out} prices"
    return original.rstrip(b"\r\n") + b"\r\n\r\n" + build().encode("ascii") + b"\r\n"

"""Turn the pawnshops into gift box shops.

    python build_ap_shops.py <Data.py or shop_boxes.json> <items.txt in> <items.txt out> <missions.txt in> <missions.txt out> [plain]

The list of boxes comes from the apworld's Data.py, or from shop_boxes.json (written from Data.py by gen_tables.py,
so the installer does not need the apworld beside it).

Only values are changed, never the shape of the files (a save stops loading when parts are added to or taken from
one of the game's own missions):
  missions.txt  every pawnshop line gets price 0 ("not sold"), except the twenty items behind the gift boxes, which
                get the box's price on all four days, with no price rise.
  items.txt     the twenty shelf props are shown as the game's own gift box (the Gift Basket key item's model) and
                named with a text of their own, 88806 to 88825 ("Archipelago Gift Basket" from patch_game.py; the
                client writes what is inside each box there). With "plain" this part is left out and the shelves keep their usual look.
The missions.txt given should already have been through build_ap_mission.py.
"""
import importlib.util
import json
import re
import sys


class Boxes:
    def __init__(self, rows):
        self.PAWNSHOP_BOXES = [tuple(row) for row in rows]


def load_data(path):
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8") as handle:
            return Boxes(json.load(handle))
    spec = importlib.util.spec_from_file_location("dr2data", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SHOP_LINE = re.compile(rb'(cMissionPawnShopAddItem \w+\s*\{\s*Item = ")([^"]+)("\s+Price = ")\d+("\s+PriceInflation = ")[^"]*(")')
GIFT_BOX = {b"AssetFilename": b"giftbox", b"MergedFilename": b"data/dynamicprops/Key_giftbasket"}
BOX_TEXT_BASE = 88806   # each box's shelf shows its own text (Data.py has the same number)


def main():
    data = load_data(sys.argv[1])
    plain = len(sys.argv) > 6 and sys.argv[6] == "plain"
    prices = {item.encode("ascii"): price for _zone, _name, _prop, item, price in data.PAWNSHOP_BOXES}
    assert len(prices) == len(data.PAWNSHOP_BOXES) == 20

    missions = open(sys.argv[4], "rb").read()
    priced = []

    def reprice(match):
        price = prices.get(match.group(2), 0)
        if price:
            priced.append(match.group(2))
        return match.group(1) + match.group(2) + match.group(3) + str(price).encode() + match.group(4) + b"0" + match.group(5)

    missions, lines = SHOP_LINE.subn(reprice, missions)
    assert lines == 177, f"expected 177 pawnshop lines, found {lines}"
    assert len(priced) == 80 and all(priced.count(item) == 4 for item in prices), "every box must be priced on all four days"
    open(sys.argv[5], "wb").write(missions)

    items = open(sys.argv[2], "rb").read()
    changed = 0
    if not plain:
        for index, (_zone, _name, prop, item, _price) in enumerate(data.PAWNSHOP_BOXES):
            block = re.search(rb'cPawnShopDisplayItem ' + prop.encode() + rb'\s*\{[^}]*\}', items)
            assert block, prop
            text = block.group(0)
            assert (b'ItemToSpawn = "' + item.encode() + b'"') in text, (prop, item)
            for key, value in list(GIFT_BOX.items()) + [(b"DisplayName", str(BOX_TEXT_BASE + index).encode())]:
                text, count = re.subn(rb'(\t' + key + rb' = ")[^"]*(")', rb'\g<1>' + value + rb'\g<2>', text)
                assert count == 1, (prop, key)
            items = items[:block.start()] + text + items[block.end():]
            changed += 1
    open(sys.argv[3], "wb").write(items)
    print(f"gift boxes: {len(prices)} priced on four days, {lines - 80} shop lines set to not sold, {changed} shelf props shown as gift boxes")


if __name__ == "__main__":
    main()

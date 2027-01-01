"""Keep old high-ID relic instances and upgrades, but offer only the Adam routes."""
import json


PATCH = "table/equipment/patches/adam_relic_compat.json"


def build_patch() -> bytes:
    """Target the original manifests without bundling them or touching a saved item."""
    patches = []

    def edit(weapon, wid, name, model, expected, changes):
        patches.append(dict(
            weapon=weapon, id=wid, source=f"weapon/w{weapon:02}/frontier_relics.json",
            expect=dict(name=name, model="weapon\\frontier\\relics\\" + model, **expected),
            set=changes,
        ))

    # The SDK skips shop=false and a null first-forge recipe independently.
    # Leave derived_from and every level untouched for existing instances.
    for weapon, wid, name, model in (
        (0, 10106, "王剑【誓约胜利】", "wk321"),
        (1, 10116, "神剑【加拉廷】", "wk478"),
        (11, 10119, "邪剑【戴因斯雷夫】", "wk477"),
    ):
        changes = {"shop": False}
        if wid == 10116:
            changes["name"] = "极神剑加拉廷"
        edit(weapon, wid, name, model, {"shop": True}, changes)

    for weapon, wid, name, model, materials in (
        (0, 10107, "双手剑Ⅰ", "wf050", [[318, 4], [319, 2], [364, 2]]),
        (1, 10117, "加拉廷", "wi503", [[1240, 3], [456, 2], [334, 3]]),
        (11, 10120, "戴因斯雷夫", "wi865", [[1444, 3], [453, 2], [334, 3]]),
    ):
        expected = {"forge_recipe": {"materials": materials, "keys": [2, 0, 0, 0]}}
        changes = {"forge_recipe": None}
        if wid == 10117:
            expected["details"] = "强化至Lv.3可派生为\r\n神剑【加拉廷】·原型。"
            changes["details"] = "强化至Lv.3可派生为\r\n神剑加拉廷。"
        edit(weapon, wid, name, model, expected, changes)

    edit(1, 10118, "神剑【加拉廷】·原型", "wi565",
         {"details": "强化至Lv.3可派生为\r\n神剑【加拉廷】。"},
         {"name": "神剑加拉廷", "details": "强化至Lv.3可派生为\r\n极神剑加拉廷。"})
    patches.sort(key=lambda p: p["id"])
    return (json.dumps({"patches": patches}, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode()

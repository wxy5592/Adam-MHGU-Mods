//! Apply declarative edits before registration. No changes to live GU tables.
use super::manifest::{self, DirHint, ParsedManifest};
use super::migration::Migration;
use alloc::{collections::BTreeMap, format, string::String, vec::Vec};
use serde::Deserialize;
use serde_json::{Map, Value};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct File {
    #[serde(default)]
    pub patches: Vec<Edit>,
    #[serde(default)]
    pub migrations: Vec<Migration>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Edit {
    weapon: u16,
    id: u16,
    // Optional guard against applying to a different mod reusing this ID.
    source: Option<String>,
    #[serde(default)]
    expect: Map<String, Value>,
    #[serde(default)]
    set: Map<String, Value>,
    #[serde(default)]
    levels: Vec<LevelEdit>,
    #[serde(default)]
    append_levels: Vec<Value>,
    #[serde(default)]
    append_effects: Vec<Value>,
    #[serde(default)]
    append_traits: Vec<Value>,
    #[serde(default)]
    append_derivations: Vec<Value>,
    #[serde(default)]
    append_derived_from: Vec<Value>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LevelEdit {
    level: u16,
    set: Map<String, Value>,
}

type Key = (u16, u16);
type Group = Vec<(String, Edit)>;

pub(super) struct Patches(BTreeMap<Key, Group>);

impl Patches {
    pub const fn new() -> Self {
        Self(BTreeMap::new())
    }

    pub fn add(&mut self, path: &str, edits: Vec<Edit>) {
        for edit in edits {
            let group = self.0.entry((edit.weapon, edit.id)).or_default();
            group.push((String::from(path), edit));
            group.sort_by(|a, b| a.0.cmp(&b.0));
        }
    }

    pub fn parse(
        &self,
        path: &str,
        bytes: &[u8],
        hint: DirHint,
        mut warn: impl FnMut(String),
    ) -> Result<ParsedManifest, String> {
        if self.0.is_empty() || !matches!(hint, DirHint::Unified | DirHint::Weapon) {
            return manifest::parse_manifest_bytes(bytes, hint);
        }
        let mut doc = manifest::decode_manifest(bytes, hint)?;
        let mut touched = Vec::new();
        if let Some(weapon) = doc.weapon {
            for row in &mut doc.equipments {
                let Some(id) = row
                    .get("id")
                    .and_then(Value::as_u64)
                    .and_then(|n| u16::try_from(n).ok())
                else {
                    continue;
                };
                let Some(group) = self.0.get(&(weapon, id)) else {
                    continue;
                };
                let edits: Vec<_> = group
                    .iter()
                    .filter(|(_, edit)| edit.source.as_deref().is_none_or(|s| s == path))
                    .collect();
                if edits.is_empty() {
                    continue;
                }
                match apply(row, &edits) {
                    Ok(result) => {
                        *row = result;
                        for (source, _) in edits {
                            if !touched.contains(source) {
                                touched.push(source.clone());
                            }
                        }
                    }
                    Err(err) => warn(format!(
                        "w{weapon} equipment {id}: {err}, keeping original row"
                    )),
                }
            }
        }
        // No presets, effects, ID reservations or recipes have been published yet.
        match manifest::parse_manifest(doc, hint) {
            Err(err) if !touched.is_empty() => {
                warn(format!(
                    "Rejected patches {touched:?}: {err}, loading original manifest"
                ));
                manifest::parse_manifest_bytes(bytes, hint)
            }
            result => result,
        }
    }
}

fn apply(original: &Value, edits: &[&(String, Edit)]) -> Result<Value, String> {
    let mut value = original.clone();
    let row = value
        .as_object_mut()
        .ok_or_else(|| String::from("not an object"))?;
    let mut writers = BTreeMap::new();
    let mut claim = |level: u16, key: &str, path: &str| {
        if let Some(first) = writers.insert((level, String::from(key)), String::from(path)) {
            return Err(format!(
                "conflict on {key} (level {level}): {first} and {path}"
            ));
        }
        Ok(())
    };
    let count = row
        .get("levels")
        .and_then(Value::as_array)
        .map_or(0, Vec::len);
    // Compare guards against the unmodified row. Apply replacements before
    // appends so another mod's new branches cannot be erased by a replacement.
    for (path, edit) in edits {
        for (key, expected) in &edit.expect {
            if original.get(key) != Some(expected) {
                return Err(format!("expected {key} does not match in {path}"));
            }
        }
        for (key, val) in &edit.set {
            if matches!(
                key.as_str(),
                "weapon" | "id" | "levels" | "effects" | "traits" | "derivations"
            ) || (key == "derived_from" && !edit.expect.contains_key(key))
            {
                return Err(format!("forbidden replacement {key} in {path}"));
            }
            claim(0, key, path)?;
            row.insert(key.clone(), val.clone());
        }
        for change in &edit.levels {
            let n = usize::from(change.level);
            if n == 0 || n > count {
                return Err(format!("invalid level {n} in {path}"));
            }
            let fields = row
                .get_mut("levels")
                .and_then(|v| v.get_mut(n - 1))
                .and_then(Value::as_object_mut)
                .ok_or_else(|| format!("missing level {n} in {path}"))?;
            for (key, val) in &change.set {
                if key == "level" {
                    return Err(format!("cannot renumber a level in {path}"));
                }
                claim(change.level, key, path)?;
                fields.insert(key.clone(), val.clone());
            }
        }
    }
    for (path, edit) in edits {
        for (key, items) in [
            ("levels", &edit.append_levels),
            ("effects", &edit.append_effects),
            ("traits", &edit.append_traits),
            ("derivations", &edit.append_derivations),
            ("derived_from", &edit.append_derived_from),
        ] {
            if items.is_empty() {
                continue;
            }
            // The index of an appended level must not depend on mod load order.
            if key == "levels" {
                claim(0, key, path)?;
            }
            let slot = row.entry(key).or_insert_with(|| Value::Array(Vec::new()));
            if key == "derived_from" && slot.is_object() {
                *slot = Value::Array(alloc::vec![slot.take()]);
            }
            let list = slot
                .as_array_mut()
                .ok_or_else(|| format!("expected {key} list in {path}"))?;
            for item in items {
                if key != "levels" && list.contains(item) {
                    continue;
                }
                list.push(item.clone());
            }
        }
    }
    Ok(value)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn run(input: &[(&str, Value)]) -> (ParsedManifest, Vec<String>) {
        let mut set = Patches::new();
        for (path, edits) in input {
            let file: File = serde_json::from_value(json!({"patches":edits})).unwrap();
            assert!(file.migrations.is_empty());
            set.add(path, file.patches);
        }
        let bytes=br#"{"weapon":16,"equipments":[{"id":4999,"price":20,"name":"A","details":"D",
            "levels":[{"attack":200}],"derived_from":{"from":4100,"level":1,"recipe":{"materials":[[3,1]]}}}]}"#;
        let mut warnings = Vec::new();
        let parsed = set
            .parse("weapon/test.json", bytes, DirHint::Weapon, |msg| {
                warnings.push(msg)
            })
            .unwrap();
        (parsed, warnings)
    }

    #[test]
    fn merges_by_identity_and_field_and_preserves_shorthand() {
        let a = json!([{"weapon":16,"id":4999,"set":{"price":111,"legacy_levels":[[15,2]]},
            "append_effects":["test:flash"],"append_levels":[{"attack":250}],
            "append_derived_from":[{"from":4200,"level":1,"recipe":{"materials":[[11,2]]}}]}]);
        let b = json!([{"weapon":16,"id":4999,"source":"weapon/test.json","levels":[{"level":1,"set":{"attack":213}}],
            "append_effects":["test:flash"],"append_traits":["test:trait"]},
            {"weapon":17,"id":4999,"set":{"price":1}},
            {"weapon":16,"id":4999,"source":"weapon/other.json","set":{"price":2}}]);
        for input in [[("b", b.clone()), ("a", a.clone())], [("a", a), ("b", b)]] {
            let (result, warnings) = run(&input);
            assert!(warnings.is_empty(), "{warnings:?}");
            let row = &result.extended_weapons[0];
            assert_eq!(row.equipment.price, 111);
            assert_eq!(row.legacy_levels, [[15, 2]]);
            assert_eq!((row.levels[0].attack, row.levels[1].attack), (213, 250));
            assert_eq!((row.effects.len(), row.traits.len()), (1, 1));
            assert_eq!(result.extended_derivations.len(), 2);
        }
    }

    #[test]
    fn same_field_rejects_the_group_and_names_both_files() {
        let edit = json!([{"weapon":16,"id":4999,"set":{"price":42}}]);
        let (result, warnings) = run(&[("a.json", edit.clone()), ("b.json", edit)]);
        assert!(warnings[0].contains("a.json") && warnings[0].contains("b.json"));
        assert_eq!(result.extended_weapons[0].equipment.price, 20);
    }

    #[test]
    fn guards_parent_replacement_and_keeps_other_branches() {
        let recipe = json!({"materials":[[3,1]]});
        let old = json!({"from":4100,"level":1,"recipe":recipe});
        let new = json!({"from":4101,"level":1,"recipe":recipe});
        let add = json!([{"weapon":16,"id":4999,"append_derived_from":[
            {"from":4102,"level":1,"recipe":recipe}]}]);
        let replace = json!([{"weapon":16,"id":4999,
            "expect":{"derived_from":old},"set":{"derived_from":new}}]);
        let (result, warnings) = run(&[("a", add), ("z", replace)]);
        assert!(warnings.is_empty(), "{warnings:?}");
        assert_eq!(
            result
                .extended_derivations
                .iter()
                .map(|e| e.from.get())
                .collect::<Vec<_>>(),
            [4101, 4102]
        );
    }

    #[test]
    fn invalid_edits_leave_the_definition_intact() {
        for invalid in [
            json!({"expect":{"price":21},"set":{"price":12}}),
            json!({"set":{"derived_from":[]}}),
            json!({"set":{"id":4101}}),
            json!({"set":{"weapon":17}}),
            json!({"set":{"rarity":0}}),
            json!({"set":{"bogus":1}}),
            json!({"levels":[{"level":0,"set":{"attack":1}}]}),
            json!({"set":{"legacy_levels":[[1,1]]}}),
            json!({"append_effects":[{"template":"a:b","preset":"c:d"}]}),
        ] {
            let mut edit = invalid;
            edit["weapon"] = json!(16);
            edit["id"] = json!(4999);
            let (result, warnings) = run(&[("bad", json!([edit]))]);
            assert_eq!(warnings.len(), 1, "{edit:?}");
            assert_eq!(result.extended_weapons[0].equipment.id.get(), 4999);
            assert_eq!(result.extended_weapons[0].levels[0].attack, 200);
        }
    }
}

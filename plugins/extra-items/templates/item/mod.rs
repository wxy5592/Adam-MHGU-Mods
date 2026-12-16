//! 复制到 src/items/<目录名>/mod.rs，填写来源和实际参数。
use mhgu_sdk::item::{ItemDefinition, ItemRowData, ItemText};

// 0 是占位值。接入注册表前必须换成已核对的永久编号。
pub(super) const ITEM: ItemDefinition = ItemDefinition {
    data: ItemRowData::material(0, 1, 0, 1, 0),
    name: ItemText::Single(c"道具名称"),
    description: ItemText::Single(c"道具说明"),
};

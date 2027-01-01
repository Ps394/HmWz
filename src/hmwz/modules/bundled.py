"""Descriptors owned by the HmWz core."""

from hmwz.modules.protocols import Contribution, ModuleDescriptor

HMWZ_CORE_DESCRIPTOR = ModuleDescriptor(
    key="hmwz",
    display_name="HmWz",
    version="0.1.0",
    commands=(
        Contribution(key="about-bot", value="hmwz.client.commands:AboutBot"),
        Contribution(key="help", value="hmwz.client.commands:Help"),
        Contribution(key="purge", value="hmwz.client.commands:Purge"),
        Contribution(
            key="roles-export-members",
            value="hmwz.client.commands:RolesExportMembers",
        ),
        Contribution(key="set-timezone", value="hmwz.client.commands:SetTimezone"),
        Contribution(
            key="snapshot",
            value="hmwz.client.snapshots.commands:SnapshotGroup",
        ),
    ),
)

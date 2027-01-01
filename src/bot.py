"""Concrete application composition for the distributed HmWz bot."""

from hs.configuration import migrate_hadesstar_activation
from hs.descriptor import HADESSTAR_DESCRIPTOR
from hmwz.__main__ import run
from hmwz.modules.protocols import ModuleDescriptor

AVAILABLE_MODULE_DESCRIPTORS: tuple[ModuleDescriptor, ...] = (HADESSTAR_DESCRIPTOR,)


def main() -> None:
    """Run HmWz with the Hades Star extension explicitly selected."""
    run(
        AVAILABLE_MODULE_DESCRIPTORS,
        normalizer=migrate_hadesstar_activation,
    )


if __name__ == "__main__":
    main()

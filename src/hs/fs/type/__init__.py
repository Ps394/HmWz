"""FS Credit donation implementation."""


def reset_result_key(
    reset_done: bool, messages_updated: bool, *, export_failed: bool = False
) -> str:
    """Select the shared response for a cycle reset of either donation type."""
    if export_failed:
        return "fs.error.reset_export"
    if not reset_done:
        return "fs.error.reset"
    if messages_updated:
        return "fs.success.reset"
    return "fs.success.reset_overview_failed"

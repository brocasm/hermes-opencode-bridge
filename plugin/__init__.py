"""hermes-opencode-bridge plugin entrypoint."""
try:
    from . import schemas, tools
except ImportError:
    import schemas, tools


def register(ctx):
    ctx.register_tool(
        name="health_check",
        toolset="hermes_opencode_bridge",
        schema=schemas.HEALTH_CHECK_SCHEMA,
        handler=tools.health_check,
    )
    ctx.register_tool(
        name="list_sessions",
        toolset="hermes_opencode_bridge",
        schema=schemas.SESSION_SCHEMA,
        handler=tools.list_sessions,
    )

    ctx.register_tool(
        name="list_pending_forms",
        toolset="hermes_opencode_bridge",
        schema=schemas.FORM_SCHEMA,
        handler=tools.list_pending_forms,
    )
    ctx.register_tool(
        name="answer_form",
        toolset="hermes_opencode_bridge",
        schema=schemas.ANSWER_SCHEMA,
        handler=tools.answer_form,
    )
    ctx.register_tool(
        name="subscribe_events",
        toolset="hermes_opencode_bridge",
        schema=schemas.SUBSCRIBE_EVENTS_SCHEMA,
        handler=tools.subscribe_events,
    )
    ctx.register_tool(
        name="launch_session",
        toolset="hermes_opencode_bridge",
        schema=schemas.LAUNCH_SESSION_SCHEMA,
        handler=tools.launch_session,
    )
    ctx.register_tool(
        name="watch_session",
        toolset="hermes_opencode_bridge",
        schema=schemas.WATCH_SESSION_SCHEMA,
        handler=tools.watch_session,
    )
    ctx.register_tool(
        name="close_session",
        toolset="hermes_opencode_bridge",
        schema=schemas.CLOSE_SESSION_SCHEMA,
        handler=tools.close_session,
    )
    ctx.register_tool(
        name="cancel_watch",
        toolset="hermes_opencode_bridge",
        schema=schemas.CANCEL_WATCH_SCHEMA,
        handler=tools.cancel_watch,
    )
    ctx.register_tool(
        name="list_watches",
        toolset="hermes_opencode_bridge",
        schema=schemas.LIST_WATCHES_SCHEMA,
        handler=tools.list_watches,
    )
    ctx.register_tool(
        name="oneshot_session",
        toolset="hermes_opencode_bridge",
        schema=schemas.ONESHOT_SESSION_SCHEMA,
        handler=tools.oneshot_session,
    )
    ctx.register_tool(
        name="pilot_workflow",
        toolset="hermes_opencode_bridge",
        schema=schemas.PILOT_WORKFLOW_SCHEMA,
        handler=tools.pilot_workflow,
    )
    ctx.register_tool(
        name="read_session_messages",
        toolset="hermes_opencode_bridge",
        schema=schemas.READ_SESSION_MESSAGES_SCHEMA,
        handler=tools.read_session_messages,
    )

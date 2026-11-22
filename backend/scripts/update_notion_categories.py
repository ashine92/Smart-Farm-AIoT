"""
Script to synchronize Notion MCP tools with the 7 Official Notion categories.
Official Categories:
1. Search and read information
2. Work together in Notion
3. Create and organize pages
4. Manage databases and views
5. Work with files
6. Reuse instructions and delegate work
7. Manage your time
"""

import asyncio
import logging
from sqlalchemy import select, update
from app.core.database import get_session_context
from app.models.mcp_tool import McpTool

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

NOTION_OFFICIAL_CATEGORIES = {
    # 1. Search and read information (17 tools)
    'notion_search': 'Search and read information',
    'notion_fetch': 'Search and read information',
    'notion_list_recent_pages': 'Search and read information',
    'notion_list_favorite_pages': 'Search and read information',
    'notion_list_shared_pages': 'Search and read information',
    'notion_list_private_pages': 'Search and read information',
    'notion_list_page_backlinks': 'Search and read information',
    'notion_query_meeting_notes': 'Search and read information',
    'notion_get_self': 'Search and read information',
    'notion_get_teams': 'Search and read information',
    'notion_get_groups': 'Search and read information',
    'notion_get_users': 'Search and read information',
    'notion_get_tool_access': 'Search and read information',
    'notion_check_mcp_next_steps': 'Search and read information',
    'notion_show_advanced_analysis_next_steps': 'Search and read information',
    'notion_memory_search': 'Search and read information',
    'notion_get_async_task': 'Search and read information',

    # 2. Work together in Notion (6 tools)
    'notion_create_comment': 'Work together in Notion',
    'notion_get_comments': 'Work together in Notion',
    'notion_update_comment': 'Work together in Notion',
    'notion_delete_comment': 'Work together in Notion',
    'notion_set_comment_reaction': 'Work together in Notion',
    'notion_set_discussion_resolved': 'Work together in Notion',

    # 3. Create and organize pages (8 tools)
    'notion_create_pages': 'Create and organize pages',
    'notion_update_page': 'Create and organize pages',
    'notion_duplicate_page': 'Create and organize pages',
    'notion_move_pages': 'Create and organize pages',
    'notion_delete_pages': 'Create and organize pages',
    'notion_restore_pages': 'Create and organize pages',
    'notion_create_folder': 'Create and organize pages',
    'notion_update_folder': 'Create and organize pages',

    # 4. Manage databases and views (7 tools)
    'notion_create_database': 'Manage databases and views',
    'notion_delete_databases': 'Manage databases and views',
    'notion_query_data_sources': 'Manage databases and views',
    'notion_query_multiple_data_sources': 'Manage databases and views',
    'notion_update_data_source': 'Manage databases and views',
    'notion_create_view': 'Manage databases and views',
    'notion_update_view': 'Manage databases and views',

    # 5. Work with files (4 tools)
    'notion_create_attachment': 'Work with files',
    'notion_download_attachment': 'Work with files',
    'notion_create_file_upload': 'Work with files',
    'notion_get_file_download_urls': 'Work with files',

    # 6. Reuse instructions and delegate work (15 tools)
    'notion_get_enabled_skills': 'Reuse instructions and delegate work',
    'notion_update_enabled_skills': 'Reuse instructions and delegate work',
    'notion_upload_skill': 'Reuse instructions and delegate work',
    'notion_download_skill': 'Reuse instructions and delegate work',
    'notion_convert_page_to_skill': 'Reuse instructions and delegate work',
    'notion_search_agents': 'Reuse instructions and delegate work',
    'notion_spawn_session': 'Reuse instructions and delegate work',
    'notion_send_message_to_session': 'Reuse instructions and delegate work',
    'notion_get_session_status': 'Reuse instructions and delegate work',
    'notion_wait_session': 'Reuse instructions and delegate work',
    'notion_stop_session': 'Reuse instructions and delegate work',
    'notion_query_sessions': 'Reuse instructions and delegate work',
    'notion_search_sessions': 'Reuse instructions and delegate work',
    'notion_list_session_events': 'Reuse instructions and delegate work',
    'notion_read_session_event': 'Reuse instructions and delegate work',

    # 7. Manage your time (8 tools)
    'notion_calendar_list_calendars': 'Manage your time',
    'notion_calendar_list_events': 'Manage your time',
    'notion_calendar_create_events': 'Manage your time',
    'notion_calendar_update_events': 'Manage your time',
    'notion_calendar_cancel_events': 'Manage your time',
    'notion_calendar_list_coworkers_events': 'Manage your time',
    'notion_calendar_list_calendar_resources': 'Manage your time',
    'notion_calendar_list_contacts': 'Manage your time',
}

async def update_categories():
    async with get_session_context() as db:
        updated_count = 0
        for tool_name, category in NOTION_OFFICIAL_CATEGORIES.items():
            stmt = (
                update(McpTool)
                .where((McpTool.name == tool_name) & (McpTool.server_id == 'notion'))
                .values(category=category)
            )
            res = await db.execute(stmt)
            updated_count += res.rowcount
        await db.commit()
        logger.info(f"Successfully updated {updated_count} Notion tools to official categories.")

if __name__ == '__main__':
    asyncio.run(update_categories())

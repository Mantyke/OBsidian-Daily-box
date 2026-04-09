import os
import sys
from datetime import datetime, timezone, timedelta
import re
from mastodon import Mastodon, MastodonAPIError
import html2text

# --- 🎯 配置（请根据您的实际情况修改默认值） ---
DEFAULT_CONFIG = {
    # Mastodon API 配置 - 强烈建议通过环境变量设置
    "instance_url": os.environ.get("MASTODON_INSTANCE_URL", "替换为 Mastodon 实例 URL，例如 https://mastodon.social"), 
    # ⚠️ 请务必替换为您的新令牌或使用环境变量
    "access_token": os.environ.get("MASTODON_ACCESS_TOKEN", "替换为 Mastodon 访问令牌"), 
    
    # 同步策略配置
    "pull_limit": 10,       # 默认的拉取数量 (在运行时可更改)
    "posts_per_page": 40,   # 每次 API 调用拉取的最大嘟文数量 (Mastodon 限制)
    "target_header": "## 🐘 Mastodon 日志", # 要插入嘟文的目标标题
    
    # Obsidian 配置
    # 路径：请替换为您的 Obsidian Vault 的【绝对根路径】
    "vault_path": os.environ.get("OBSIDIAN_VAULT_PATH", r"替换为你的 Obsidian Vault 的绝对路径，例如 C:\Users\YourName\ObsidianVault"), 
    "journal_dir": "替换为你想存储日志的子目录，例如 Daily", # 日志文件存储的子目录（相对于 vault_path）
    "date_format": "%Y-%m-%d", # 文件名日期格式
    "id_file_name": "synced_ids.txt" # 存储已同步 ID 的文件名称
}
# ------------------------------------


# --- ID 文件管理函数 ---

def load_synced_ids(full_path: str) -> set:
    """从去重文件中加载所有已同步的嘟文 ID。"""
    if not os.path.exists(full_path):
        return set()
    try:
        with open(full_path, 'r', encoding='utf-8') as f:
            # 读取所有行，去除空白，并过滤掉空行
            return {line.strip() for line in f if line.strip()}
    except Exception as e:
        print(f"警告: 读取去重文件 {full_path} 失败: {e}", file=sys.stderr)
        return set()

def append_new_ids(full_path: str, new_ids: list[str]):
    """将新的嘟文 ID 追加写入去重文件。"""
    if not new_ids:
        return
    try:
        # 确保目录存在
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        # 以追加模式写入
        with open(full_path, 'a', encoding='utf-8') as f:
            for post_id in new_ids:
                f.write(f"{post_id}\n")
        print(f"💾 成功将 {len(new_ids)} 个新 ID 写入 {os.path.basename(full_path)} 进行去重。")
    except Exception as e:
        print(f"错误: 写入去重文件 {full_path} 失败: {e}", file=sys.stderr)


# --- 辅助函数 ---

def get_config_and_args():
    """从环境变量中解析配置，并交互式获取 pull_limit。"""
    
    config = DEFAULT_CONFIG.copy()
    
    # 交互式获取 pull_limit
    print("\n--- Mastodon to Obsidian 同步配置 ---")
    while True:
        try:
            # 提示用户输入，并显示默认值
            limit_input = input(f"请输入本次同步尝试拉取的最大嘟文数量 (默认: {config['pull_limit']}): ")
            
            if limit_input.strip() == "":
                # 用户按回车，使用默认值
                print(f"使用默认拉取数量: {config['pull_limit']}")
                break
            
            # 尝试转换为整数
            new_limit = int(limit_input)
            if new_limit <= 0:
                print("⚠️ 数量必须是正整数，请重新输入。")
                continue
            
            config["pull_limit"] = new_limit
            break
            
        except ValueError:
            print("❌ 输入无效，请输入一个整数。")
            
    # 检查必要配置
    if not all([config["access_token"], config["instance_url"], config["vault_path"]]):
        print("❌ 错误: 缺少必要的配置 (Token, Instance URL, 或 Vault Path)。请检查代码中的 DEFAULT_CONFIG 或环境变量。", file=sys.stderr)
        sys.exit(1)
        
    return config

def format_status_to_md(status: dict) -> str:
    """
    将单个 Mastodon 状态对象格式化为简洁的 Markdown 字符串。
    保持与用户提供的示例一致。
    """
    
    # 1. 内容处理
    h = html2text.HTML2Text()
    h.body_width = 0 
    content_md = h.handle(status.content).strip()
    
    # 转换为本地时间
    created_at_local = status.created_at.astimezone(datetime.now(timezone.utc).astimezone().tzinfo)
    time_str = created_at_local.strftime('%H:%M:%S')

    # 2. 构建格式化内容 (去除空行)
    content_lines = content_md.split('\n')
    indented_content = ""
    
    # 迭代所有行，只处理非空行，并将其格式化为二级列表项
    for line in content_lines:
        stripped_line = line.strip()
        if stripped_line:
            # 使用制表符 + 列表符号
            indented_content += f"\t- {stripped_line}\n" 
            
    # 3. 构造最终 Markdown 字符串
    markdown = f"""
- **{time_str}**
{indented_content.rstrip()}
    - **嘟文地址：** {status.url}"""
    
    # 4. 附加媒体信息 (保持与地址相同的缩进级别)
    if status.media_attachments:
        media_links = [f"[{att.description or '媒体'}]({att.url})" 
                        for i, att in enumerate(status.media_attachments)]
        markdown += f"""
    - **媒体链接：** {', '.join(media_links)}"""
            
    return markdown

def find_file_in_vault(vault_path: str, filename: str) -> str | None:
    """在 Vault 根路径下递归查找指定文件名的文件，返回其完整路径，否则返回 None。"""
    
    if not os.path.exists(vault_path):
        return None
        
    # 遍历 vault_path 下的所有文件和文件夹
    for root, dirs, files in os.walk(vault_path):
        if filename in files:
            # 找到匹配的文件，返回其完整路径
            return os.path.join(root, filename)
    
    return None


def write_to_obsidian_journal(full_path, target_header, post_contents_map, file_date_str):
    """将聚合后的帖子内容安全地插入到 Obsidian 文件中。"""
    
    # 将所有新帖子内容合并，并在末尾添加一个空行，确保与后续内容的间隔
    new_posts_content = "\n".join(post_contents_map) + "\n"
    
    if not os.path.exists(full_path):
        # 1. 文件不存在，创建并写入基础结构
        print(f"📄 创建新文件: {os.path.basename(full_path)} 在 {os.path.dirname(full_path)}")
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        
        # 使用文件名日期作为主标题
        initial_content = f"# {file_date_str}\n\n{target_header}\n{new_posts_content}"
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(initial_content.strip() + "\n")
        return

    # 2. 文件存在，进行读取、检查、修改和写入
    with open(full_path, 'r+', encoding='utf-8') as f:
        content = f.read()
        
        # 查找目标标题位置
        header_index = content.find(target_header)
        
        if header_index != -1:
            # 找到标题：定位到标题后的第一个换行符
            insert_point = content.find('\n', header_index) + 1 
            # 确保插入点有效
            if insert_point <= header_index:
                insert_point = header_index + len(target_header)
                
            # 插入新内容：确保新内容前有一个空行
            if insert_point < len(content) and content[insert_point:insert_point+1].strip() != '':
                new_posts_content = '\n' + new_posts_content

            new_content = content[:insert_point] + new_posts_content.rstrip() + content[insert_point:]
            
            f.seek(0)
            f.write(new_content.strip() + "\n")
            f.truncate()
            print(f"✨ 成功插入 {len(post_contents_map)} 篇新帖子到目标标题下: {os.path.basename(full_path)}")
        else:
            # 未找到标题：在文件末尾追加新标题和内容
            content += f"\n\n{target_header}\n{new_posts_content}"
            
            f.seek(0)
            f.write(content.strip() + "\n")
            f.truncate()
            print(f"✨ 成功在文件末尾新增标题并插入 {len(post_contents_map)} 篇帖子到: {os.path.basename(full_path)}")


# --- 主逻辑 ---

def main():
    config = get_config_and_args()
    
    # 确定 ID 文件路径
    id_file_path = os.path.join(config["vault_path"], config["id_file_name"])
    
    # 1. 加载所有已同步的 ID
    existing_ids = load_synced_ids(id_file_path)
    print(f"去重库中已存在 {len(existing_ids)} 个嘟文 ID。")
    
    # 用于收集本次运行中新增的 ID
    newly_synced_ids = [] 
    
    try:
        # 2. 连接 Mastodon
        m = Mastodon(
            access_token = config["access_token"],
            api_base_url = config["instance_url"]
        )
        
        me = m.me()
        print(f"👤 正在拉取用户 {me.acct} 的嘟文...")

        # 3. 循环拉取最新的帖子
        all_statuses = []
        oldest_id = None 
        
        while len(all_statuses) < config["pull_limit"]:
            statuses_page = m.account_statuses(
                me.id, 
                limit=config["posts_per_page"], 
                max_id=oldest_id,
                exclude_replies=True,
                exclude_reblogs=True
            )
            
            if not statuses_page:
                break 
                
            all_statuses.extend(statuses_page)
            oldest_id = statuses_page[-1].id 
            
            print(f"📥 已拉取 {len(all_statuses)}/{config['pull_limit']} 篇嘟文... (继续分页)")
        
        statuses_to_process = all_statuses[:config["pull_limit"]]
        print(f"✅ 最终筛选出 {len(statuses_to_process)} 篇嘟文进行处理。")

        # 4. 按日期聚合和去重
        aggregated_posts = {} 
        posts_skipped_count = 0
        
        for status in reversed(statuses_to_process): # 从旧到新处理，保证顺序
            status_id_str = str(status.id)

            # **去重检查**：检查 ID 是否已在去重文件中
            if status_id_str in existing_ids:
                 posts_skipped_count += 1
                 continue
                 
            created_at: datetime = status.created_at
            created_at_local = created_at.astimezone(datetime.now(timezone.utc).astimezone().tzinfo)
            
            # 确定文件名和路径
            date_str_for_filename = created_at_local.strftime(config["date_format"])
            filename = date_str_for_filename + '.md'
            
            # 查找文件路径 (如果文件已存在，使用已存在的路径，否则使用默认路径)
            found_full_path = find_file_in_vault(config["vault_path"], filename)
            full_path = found_full_path if found_full_path else os.path.join(config["vault_path"], config["journal_dir"], filename)

            # 构建帖子内容
            post_content_md = format_status_to_md(status)
            
            # 聚合
            if date_str_for_filename not in aggregated_posts:
                aggregated_posts[date_str_for_filename] = []
            
            aggregated_posts[date_str_for_filename].append({
                'content': post_content_md,
                'full_path': full_path
            })
            
            # 标记为已处理，并收集新 ID
            existing_ids.add(status_id_str) # 添加到内存集，防止本次运行中出现重复
            newly_synced_ids.append(status_id_str) 

        print(f"➡️ 共跳过 {posts_skipped_count} 篇已同步嘟文。")
        print(f"📝 准备写入 {len(aggregated_posts)} 个日期的日志文件，共 {len(newly_synced_ids)} 篇新嘟文...")

        # 5. 写入 Obsidian 文件
        for date_key, posts_data_list in aggregated_posts.items():
            
            full_path_to_write = posts_data_list[0]['full_path']
            posts_list = [data['content'] for data in posts_data_list]
            
            # 格式化文件日期标题
            try:
                date_for_title = datetime.strptime(date_key, config["date_format"])
                file_date_str = date_for_title.strftime('%Y年%m月%d日')
            except ValueError:
                file_date_str = date_key 
            
            write_to_obsidian_journal(
                full_path_to_write, 
                config["target_header"], 
                posts_list, 
                file_date_str
            )

        # 6. 更新 ID 文件
        append_new_ids(id_file_path, newly_synced_ids)

    except MastodonAPIError as e:
        print(f"\n❌ Mastodon API 错误 (检查令牌和实例地址): {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 发生未知错误: {e}", file=sys.stderr)
        sys.exit(1)
        
    print("\n🎉 同步完成!")

if __name__ == "__main__":
    main()
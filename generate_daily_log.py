import requests
import re
import os
from datetime import datetime, timedelta

# 配置
iCloud_calendar_url = "=在这里配置你的iCloud日历的公开URL"
obsidian_daily_dir = "在这里配置你的Obsidian日记文件夹路径"
calendar_file = "calendar.ics"

# 检查现有ICS文件的日期范围
def check_ics_date_range(file_path):
    """检查ICS文件包含的日期范围"""
    if not os.path.exists(file_path):
        return None, None
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 提取所有事件的开始时间
        dtstart_pattern = r'DTSTART.*?:(\d{8}T\d{6})'
        dtstart_matches = re.findall(dtstart_pattern, content)
        
        if not dtstart_matches:
            return None, None
        
        # 提取日期部分
        dates = [match[:8] for match in dtstart_matches]
        min_date = min(dates)
        max_date = max(dates)
        
        return min_date, max_date
    except Exception as e:
        print(f"检查ICS文件日期范围出错: {str(e)}")
        return None, None

# 下载日历文件
def download_calendar(url, output_file=None, required_start_date=None, required_end_date=None):
    """下载日历文件，智能判断是否需要更新"""
    if output_file is None:
        output_file = calendar_file
    
    # 检查现有文件的日期范围
    current_min_date, current_max_date = check_ics_date_range(output_file)
    
    # 判断是否需要下载新文件
    need_download = True
    if current_min_date and current_max_date:
        # 检查现有文件是否覆盖了所需日期范围
        if required_start_date and required_end_date:
            if current_min_date <= required_start_date and current_max_date >= required_end_date:
                need_download = False
                print(f"现有ICS文件已包含所需日期范围 ({current_min_date} 到 {current_max_date})")
        else:
            # 如果没有指定日期范围，使用当前文件
            need_download = False
            print(f"使用现有ICS文件 (包含日期: {current_min_date} 到 {current_max_date})")
    
    # 如果需要下载
    if need_download:
        try:
            print("正在下载日历文件...")
            response = requests.get(url, timeout=30)
            if response.status_code == 200:
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(response.text)
                print(f"成功下载日历文件: {output_file}")
                return True
            else:
                print(f"下载失败，状态码: {response.status_code}")
                # 检查是否存在本地文件
                if os.path.exists(output_file):
                    print(f"使用本地现有文件: {output_file}")
                    return True
                return False
        except Exception as e:
            print(f"下载出错: {str(e)}")
            # 检查是否存在本地文件
            if os.path.exists(output_file):
                print(f"使用本地现有文件: {output_file}")
                return True
            return False
    else:
        return True

# 解析日历文件
def parse_calendar(target_date, file_path=None):
    """解析日历文件，提取指定日期的事件"""
    if file_path is None:
        file_path = calendar_file
    
    events = []
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 提取所有事件
    event_pattern = r'BEGIN:VEVENT(.*?)END:VEVENT'
    event_matches = re.findall(event_pattern, content, re.DOTALL)
    
    for event_data in event_matches:
        # 提取开始时间
        dtstart_match = re.search(r'DTSTART.*?:(\d{8}T\d{6})', event_data)
        if not dtstart_match:
            continue
        start_time_str = dtstart_match.group(1)
        start_date = start_time_str[:8]
        
        # 检查是否是目标日期
        if start_date != target_date:
            continue
        
        # 提取结束时间
        dtend_match = re.search(r'DTEND.*?:(\d{8}T\d{6})', event_data)
        if not dtend_match:
            continue
        end_time_str = dtend_match.group(1)
        
        # 提取摘要
        summary_match = re.search(r'SUMMARY:(.*?)\n', event_data)
        summary = summary_match.group(1) if summary_match else ""
        
        # 提取描述（包含备注）
        description_match = re.search(r'DESCRIPTION:(.*?)(?=DTEND|DTSTAMP|LAST-MODIFIED)', event_data, re.DOTALL)
        description = description_match.group(1).strip() if description_match else ""
        
        # 提取备注
        remark = ""
        # 匹配"备注:"后面的所有内容，直到字符串结束或遇到新的字段
        remark_match = re.search(r'备注:(.*?)(?=\n\S+:|$)', description, re.DOTALL)
        if remark_match:
            # 移除备注中的所有换行符和多余空格，包括\n字符串和实际的换行符
            remark = remark_match.group(1).replace('\n', ' ').replace('\\n', ' ').strip()
        
        # 解析时间
        start_time = datetime.strptime(start_time_str, '%Y%m%dT%H%M%S')
        end_time = datetime.strptime(end_time_str, '%Y%m%dT%H%M%S')
        
        # 计算时长
        duration = end_time - start_time
        duration_minutes = int(duration.total_seconds() / 60)
        hours = duration_minutes // 60
        minutes = duration_minutes % 60
        duration_str = f"{hours}小时{minutes}分钟" if hours > 0 else f"{minutes}分钟"
        
        # 构建事件对象
        event = {
            "start_time": start_time.strftime('%H:%M'),
            "end_time": end_time.strftime('%H:%M'),
            "summary": summary,
            "remark": remark,
            "duration": duration_str,
            "duration_minutes": duration_minutes
        }
        events.append(event)
    
    return events

# 按类型分组并合并事件
def group_events(events):
    """按类型分组并合并事件"""
    grouped = {}
    
    for event in events:
        # 提取类型和内容
        match = re.search(r'(.*?)#(.*?) - (.*)', event['summary'])
        if match:
            emoji, category, content = match.groups()
            key = f"{emoji}生活" if category == "生活" else f"{emoji}{category}"
            content_key = f"{key} - {content.split(' - ')[0]}"
        else:
            content_key = event['summary']
        
        if content_key not in grouped:
            grouped[content_key] = {
                "total_minutes": 0,
                "items": []
            }
        
        grouped[content_key]['total_minutes'] += event['duration_minutes']
        grouped[content_key]['items'].append(event)
    
    return grouped

# 生成Daily Log
def generate_daily_log(events):
    """生成Daily Log格式"""
    if not events:
        return "## 📋 Log\n> [!example] 0小时0分钟，0个日程\n> 无今日日历事件"
    
    grouped = group_events(events)
    
    # 计算总时长和事件数
    total_minutes = sum(event['duration_minutes'] for event in events)
    total_hours = total_minutes // 60
    total_mins = total_minutes % 60
    total_duration = f"{total_hours}小时{total_mins}分钟" if total_hours > 0 else f"{total_mins}分钟"
    total_events = len(events)
    
    # 生成内容
    lines = ["## 📋 Log", f"> [!example] {total_duration}，{total_events}个日程"]
    
    for i, (key, data) in enumerate(grouped.items(), 1):
        # 计算组时长
        group_hours = data['total_minutes'] // 60
        group_mins = data['total_minutes'] % 60
        group_duration = f"{group_hours}小时{group_mins}分钟" if group_hours > 0 else f"{group_mins}分钟"
        
        # 添加组标题
        lines.append(f"> {i}. **{key}（{group_duration}）**  ")
        
        # 添加组内事件
        for item in data['items']:
            content_part = item['summary'].split(' - ', 1)[1] if ' - ' in item['summary'] else item['summary']
            if item['remark']:
                # 移除备注中的换行符，确保格式正确
                clean_remark = item['remark'].replace('\n', ' ').replace('\\n', ' ').strip()
                # 将备注添加到内容后面，确保格式正确
                content_part = f"{content_part} - {clean_remark}"
            # 确保整行内容格式正确，移除所有可能的换行符
            # 确保duration没有换行符
            clean_duration = item['duration'].replace('\n', ' ').replace('\\n', ' ').strip()
            line = f">   {item['start_time']} - {item['end_time']} {content_part}（{clean_duration}）"
            # 移除所有换行符
            line = line.replace('\n', ' ').replace('\\n', ' ')
            lines.append(line)
    
    # 确保每一行都没有换行符
    clean_lines = []
    for line in lines:
        # 移除所有换行符和多余空格
        clean_line = line.replace('\n', ' ').strip()
        if clean_line:
            clean_lines.append(clean_line)
    
    result = "\n".join(clean_lines)
    # 打印生成的内容，以便调试
    print("生成的Daily Log内容：")
    print(result)
    return result

# 追加到Obsidian日记文件
def append_to_obsidian(daily_log, date_str):
    """追加到Obsidian日记文件"""
    year = date_str[:4]
    month = date_str[4:6]
    day = date_str[6:8]
    
    # 构建文件路径
    file_path = os.path.join(obsidian_daily_dir, year, f"{year}-{month}", f"{year}-{month}-{day}.md")
    
    # 检查文件是否存在
    if not os.path.exists(file_path):
        print(f"文件不存在: {file_path}")
        return False
    
    # 读取文件内容
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 检查是否已有## 📋 Log标题
    if "## 📋 Log" in content:
        print(f"  文件已存在## 📋 Log，跳过: {file_path}")
        return True  # 返回True表示已处理（跳过）
    
    # 在文件末尾添加
    new_content = content + "\n\n" + daily_log
    
    # 写入文件
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(new_content)
    
    return True

# 生成指定月份的所有Daily Log
def generate_monthly_logs(year_month):
    """生成指定月份的所有Daily Log"""
    year = int(year_month[:4])
    month = int(year_month[4:6])
    
    # 计算月份的天数
    if month == 12:
        next_month = 1
        next_year = year + 1
    else:
        next_month = month + 1
        next_year = year
    
    # 计算月份的第一天和最后一天
    first_day = datetime(year, month, 1)
    last_day = datetime(next_year, next_month, 1) - timedelta(days=1)
    
    print(f"生成 {year_month} 月的 Daily Log...")
    print(f"开始日期: {first_day.strftime('%Y%m%d')}")
    print(f"结束日期: {last_day.strftime('%Y%m%d')}")
    
    # 下载日历文件
    download_success = download_calendar(iCloud_calendar_url, required_start_date=first_day.strftime('%Y%m%d'), required_end_date=last_day.strftime('%Y%m%d'))
    # 即使下载失败，只要本地有文件就继续处理
    if not download_success and not os.path.exists(calendar_file):
        print("下载日历文件失败，且本地没有文件")
        return
    
    # 生成每一天的Daily Log
    current_day = first_day
    while current_day <= last_day:
        date_str = current_day.strftime('%Y%m%d')
        print(f"\n处理 {date_str}...")
        
        # 解析日历文件
        events = parse_calendar(date_str)
        
        # 生成Daily Log
        daily_log = generate_daily_log(events)
        
        # 追加到Obsidian日记文件
        if append_to_obsidian(daily_log, date_str):
            print(f"  成功追加到Obsidian日记文件")
        else:
            print(f"  追加失败")
        
        # 移动到下一天
        current_day += timedelta(days=1)

# 生成指定日期范围的所有Daily Log
def generate_date_range_logs(start_date_str, end_date_str):
    """生成指定日期范围的所有Daily Log"""
    # 解析日期
    start_date = datetime.strptime(start_date_str, '%Y%m%d')
    end_date = datetime.strptime(end_date_str, '%Y%m%d')
    
    print(f"生成 {start_date_str} 到 {end_date_str} 的 Daily Log...")
    
    # 下载日历文件
    download_success = download_calendar(iCloud_calendar_url, required_start_date=start_date_str, required_end_date=end_date_str)
    # 即使下载失败，只要本地有文件就继续处理
    if not download_success and not os.path.exists(calendar_file):
        print("下载日历文件失败，且本地没有文件")
        return
    
    # 生成每一天的Daily Log
    current_day = start_date
    while current_day <= end_date:
        date_str = current_day.strftime('%Y%m%d')
        print(f"\n处理 {date_str}...")
        
        # 解析日历文件
        events = parse_calendar(date_str)
        
        # 生成Daily Log
        daily_log = generate_daily_log(events)
        
        # 追加到Obsidian日记文件
        if append_to_obsidian(daily_log, date_str):
            print(f"  成功追加到Obsidian日记文件")
        else:
            print(f"  追加失败")
        
        # 移动到下一天
        current_day += timedelta(days=1)

# 清理临时文件
def cleanup_temp_files():
    """清理临时文件"""
    try:
        if os.path.exists(calendar_file):
            os.remove(calendar_file)
            print(f"已删除临时日历文件: {calendar_file}")
    except Exception as e:
        print(f"清理临时文件出错: {str(e)}")

# 主函数
def main(date_str=None):
    """主函数"""
    try:
        # 如果没有指定日期，提示用户需要指定日期或月份
        if not date_str:
            print("请指定日期或月份参数：")
            print("  - 指定月份：YYYYMM（如202604表示2026年4月）")
            print("  - 指定日期范围：YYYYMMDD-YYYYMMDD（如20260401-20260430）")
            print("  - 指定单日：YYYYMMDD（如20260408）")
            return
        
        # 检查是否是日期范围格式（YYYYMMDD-YYYYMMDD）
        if '-' in date_str:
            start_date_str, end_date_str = date_str.split('-')
            # 验证日期格式
            try:
                datetime.strptime(start_date_str, '%Y%m%d')
                datetime.strptime(end_date_str, '%Y%m%d')
            except ValueError:
                print("日期格式错误，请输入YYYYMMDD-YYYYMMDD格式的日期范围")
                return
            # 生成日期范围的Daily Log
            generate_date_range_logs(start_date_str, end_date_str)
        # 检查是否是月份格式（YYYYMM）
        elif len(date_str) == 6:
            # 生成整个月份的Daily Log
            generate_monthly_logs(date_str)
        else:
            # 生成指定日期的Daily Log
            print(f"生成 {date_str} 的 Daily Log...")
            
            # 下载日历文件
            download_success = download_calendar(iCloud_calendar_url, required_start_date=date_str, required_end_date=date_str)
            # 即使下载失败，只要本地有文件就继续处理
            if not download_success and not os.path.exists(calendar_file):
                print("下载日历文件失败，且本地没有文件")
                return
            
            # 解析日历文件
            events = parse_calendar(date_str)
            
            # 生成Daily Log
            daily_log = generate_daily_log(events)
            
            # 追加到Obsidian日记文件
            if append_to_obsidian(daily_log, date_str):
                print("成功追加到Obsidian日记文件")
            else:
                print("追加失败")
    finally:
        # 清理临时文件
        cleanup_temp_files()

if __name__ == "__main__":
    import sys
    # 解析命令行参数
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        # 示例：生成2026年4月6日的Daily Log
        main("20260406")
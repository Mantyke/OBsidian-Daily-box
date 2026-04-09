<%*
// 获取当前日期
let today = moment().format('YYYY-MM-DD');
let year = moment().format('YYYY');
let yearMonth = moment().format('YYYY-MM');

// 尝试两种路径查找当天日记
let possiblePaths = [
    'Daily/' + year + '/' + yearMonth + '/' + today + '.md',
    'Daily/' + year + '/' + today + '.md'
];

let dailyFile = null;
let dailyNotePath = '';

for (let path of possiblePaths) {
    let file = app.vault.getAbstractFileByPath(path);
    if (file) {
        dailyFile = file;
        dailyNotePath = path;
        break;
    }
}

if (!dailyFile) {
    new Notice('未找到当天日记文件: ' + today + '.md');
    return;
}

// 打开日记文件
let leaf = app.workspace.getLeaf();
await leaf.openFile(dailyFile);

// 读取文件内容
let content = await app.vault.read(dailyFile);
let lines = content.split('\n');

// 查找目标位置
let targetLineIndex = -1;
let insertPosition = -1;

// 1. 先查找 📫 今日 Log 区域
let logBlockStart = -1;
let logBlockEnd = -1;

for (let i = 0; i < lines.length; i++) {
    if (lines[i].includes('📫 今日 Log')) {
        logBlockStart = i;
        // 查找区域结束位置（分割线、新的引用块、下一个 ## 标题、或连续空行）
        for (let j = i + 1; j < lines.length; j++) {
            if (lines[j].trim() === '---' ||                           // 分割线
                lines[j].match(/^>\s*\[!(\w+)\]/) ||                  // 新的引用块
                lines[j].match(/^##\s+/) ||                            // 下一个标题
                (lines[j].trim() === '' && lines[j-1] && lines[j-1].trim() === '')) {  // 连续空行
                logBlockEnd = j;
                break;
            }
        }
        // 如果没找到结束，到文件末尾
        if (logBlockEnd === -1) {
            logBlockEnd = lines.length;
        }
        break;
    }
}

// 在 📫 今日 Log 区域内查找最后一个一级节点时间戳
if (logBlockStart !== -1) {
    let lastTopLevelTimeStampLine = -1;
    
    for (let i = logBlockStart; i < logBlockEnd; i++) {
        // 只匹配一级节点的时间戳（以 - 开头）
        if (lines[i].match(/^-\s*(\[([ x])\]\s*)?\*\*\d{2}:\d{2}\*\*/)) {
            lastTopLevelTimeStampLine = i;
        }
    }
    
    if (lastTopLevelTimeStampLine !== -1) {
        // 找到最后一个一级节点后，需要跳过所有二级节点，在它们之后插入
        let insertAfterLine = lastTopLevelTimeStampLine;
        // 检查后续行是否为二级节点（以空格或制表符开头，不是新的一级节点）
        for (let j = lastTopLevelTimeStampLine + 1; j < logBlockEnd; j++) {
            // 如果遇到新的一级节点或空行，停止
            if (lines[j].match(/^-\s*(\[([ x])\]\s*)?\*\*\d{2}:\d{2}\*\*/) || 
                lines[j].trim() === '' ||
                lines[j].match(/^---/) ||
                lines[j].match(/^>\s*\[!(\w+)\]/) ||
                lines[j].match(/^##\s+/)) {
                break;
            }
            insertAfterLine = j;
        }
        targetLineIndex = insertAfterLine + 1;
    } else {
        // 在 📫 今日 Log 下一行插入
        targetLineIndex = logBlockStart + 1;
    }
} else {
    // 2. 没有 📫 今日 Log，查找 ## 🌵Daily 标题
    let dailyHeadingIndex = -1;
    
    for (let i = 0; i < lines.length; i++) {
        if (lines[i].match(/^##\s+🌵\s*Daily/i)) {
            dailyHeadingIndex = i;
            break;
        }
    }
    
    if (dailyHeadingIndex !== -1) {
        // 在 Daily 标题下查找最后一个一级节点时间戳（直到下一个 ## 标题）
        let nextHeadingIndex = lines.length;
        for (let i = dailyHeadingIndex + 1; i < lines.length; i++) {
            if (lines[i].match(/^##\s+/)) {
                nextHeadingIndex = i;
                break;
            }
        }
        
        let lastTopLevelTimeStampLine = -1;
        for (let i = dailyHeadingIndex + 1; i < nextHeadingIndex; i++) {
            if (lines[i].match(/^-\s*(\[([ x])\]\s*)?\*\*\d{2}:\d{2}\*\*/)) {
                lastTopLevelTimeStampLine = i;
            }
        }
        
        if (lastTopLevelTimeStampLine !== -1) {
            // 找到最后一个一级节点后，需要跳过所有二级节点，在它们之后插入
            let insertAfterLine = lastTopLevelTimeStampLine;
            // 检查后续行是否为二级节点（以空格或制表符开头，不是新的一级节点）
            for (let j = lastTopLevelTimeStampLine + 1; j < nextHeadingIndex; j++) {
                // 如果遇到新的一级节点或空行，停止
                if (lines[j].match(/^-\s*(\[([ x])\]\s*)?\*\*\d{2}:\d{2}\*\*/) || 
                    lines[j].trim() === '' ||
                    lines[j].match(/^---/) ||
                    lines[j].match(/^>\s*\[!(\w+)\]/) ||
                    lines[j].match(/^##\s+/)) {
                    break;
                }
                insertAfterLine = j;
            }
            targetLineIndex = insertAfterLine + 1;
        } else {
            targetLineIndex = dailyHeadingIndex + 1;
        }
    } else {
        new Notice('未找到 ## 🌵Daily 标题');
        return;
    }
}

// 生成时间戳
let currentTime = moment().format('HH:mm');
let newTimeStampLine = '- **' + currentTime + '** ';

// 时间戳行不需要引用块前缀，直接插入即可

// 插入新行
lines.splice(targetLineIndex, 0, newTimeStampLine);
let newContent = lines.join('\n');

// 写入文件
await app.vault.modify(dailyFile, newContent);

// 设置光标位置
let editor = app.workspace.activeEditor?.editor;
if (editor) {
    let cursorLine = targetLineIndex;
    let cursorCh = newTimeStampLine.length;
    editor.setCursor({ line: cursorLine, ch: cursorCh });
}
%>
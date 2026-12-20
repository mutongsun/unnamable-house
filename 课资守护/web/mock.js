/* mock.js —— 离线预览用的示例数据（与本地接口同形）。
   连上本地服务时不会用到它，只是在直接双击 html 时撑起界面。 */

window.MOCK = {
  overview: {
    summary: { courses: 6, today: 3, notices: 1, archived: 42, tasks: 4 },
    rows: [
      { course: '大学英语', name: '期末考试安排通知', kind: '通知', status: '待确认', note: '2026-12-18', time: '09:12' },
      { course: '高等数学', name: '第8章 级数课件.pptx', kind: '课件', status: '已归档', note: '2026春/高等数学/课件/第8章 级数课件.pptx', time: '09:05' },
      { course: '数据结构', name: '实验三报告模板.docx', kind: '实验', status: '已归档', note: '2026春/数据结构/实验/实验三报告模板.docx', time: '08:47' },
      { course: '操作系统', name: '群文件：复习提纲.pdf', kind: '参考资料', status: '已归档', note: '2026春/操作系统/参考资料/复习提纲.pdf', time: '08:31' },
      { course: '形势与政策', name: '论文提交要求', kind: '作业', status: '已归档', note: '2026春/形势与政策/作业/论文提交要求.pdf', time: '08:20' }
    ],
    plan: { enabled: true, interval: 10, checkWeb: true, maxDepth: 3, nextRun: '每 10 分钟', library: 'D:\\课资库', semester: '2026春' },
    lastRun: { title: '扫描完成', at: '12-19 09:12', lines: ['新归档 3 份，重复跳过 1 份，新通知 1 条'] },
    notices: [{ id: 1, title: '期末考试安排通知', course: '大学英语', published: '2026-12-18' }]
  },
  courses: [
    { name: '高等数学', enabled: true, keywords: ['高数', '数学'], teacher: '', today: 1, sources: 1, folder: 'D:\\课资库\\2026春\\高等数学' },
    { name: '数据结构', enabled: true, keywords: ['数据结构', 'ds'], teacher: '', today: 1, sources: 1, folder: 'D:\\课资库\\2026春\\数据结构' },
    { name: '大学英语', enabled: true, keywords: ['英语', 'english'], teacher: '', today: 0, sources: 1, folder: 'D:\\课资库\\2026春\\大学英语' },
    { name: '操作系统', enabled: true, keywords: ['操作系统', 'os'], teacher: '', today: 1, sources: 0, folder: 'D:\\课资库\\2026春\\操作系统' },
    { name: '形势与政策', enabled: true, keywords: ['形势', '政策'], teacher: '', today: 0, sources: 0, folder: 'D:\\课资库\\2026春\\形势与政策' },
    { name: '线性代数', enabled: false, keywords: ['线代'], teacher: '', today: 0, sources: 0, folder: 'D:\\课资库\\2026春\\线性代数' }
  ],
  sources: [
    { id: 's1', kind: 'folder', kindLabel: '本地文件夹', label: '高数组群文件', course: '高等数学', path: 'D:\\WeChat Files\\群文件', url: '', enabled: true, state: '正常', keywords: [] },
    { id: 's2', kind: 'folder', kindLabel: '本地文件夹', label: '数据结构群文件', course: '数据结构', path: 'D:\\Tencent Files\\FileRecv', url: '', enabled: true, state: '正常', keywords: [] },
    { id: 's3', kind: 'web', kindLabel: '公告页', label: '教务处通知', course: '大学英语', path: '', url: 'https://jwc.example.edu.cn/notice/', enabled: true, state: '正常', keywords: [] }
  ],
  logs: [
    { id: 'e1', time: '12-19 09:12', method: '扫描完成', object: '—', result: '记录', note: '新归档 3 份，重复跳过 1 份，新通知 1 条' },
    { id: 'e2', time: '12-19 09:12', method: '新通知', object: '大学英语', result: '通知', note: '来自 教务处通知' },
    { id: 'e3', time: '12-19 09:05', method: '归档', object: '高等数学', result: '课件', note: '来自 高数组群文件 → 2026春/高等数学/课件/第8章 级数课件.pptx' },
    { id: 'e4', time: '12-19 08:47', method: '归档', object: '数据结构', result: '实验', note: '来自 数据结构群文件 → 2026春/数据结构/实验/实验三报告模板.docx' },
    { id: 'e5', time: '12-19 08:31', method: '重复跳过', object: '操作系统', result: '参考资料', note: '与已归档资料内容相同，只记录不复制' }
  ],
  tasks: {
    summary: { total: 8, pending: 4, done: 4 },
    items: [
      { id: 1, course: '高等数学', title: '1.1 函数的概念', done: false, source: '高数任务点', firstSeen: '12-18 09:10', updated: '12-20 00:08' },
      { id: 2, course: '高等数学', title: '1.2 极限的定义', done: false, source: '高数任务点', firstSeen: '12-18 09:10', updated: '12-20 00:08' },
      { id: 3, course: '高等数学', title: '1.3 连续与间断', done: false, source: '高数任务点', firstSeen: '12-18 09:10', updated: '12-18 09:10' },
      { id: 4, course: '数据结构', title: '实验三 报告', done: false, source: '数据结构任务点', firstSeen: '12-19 08:20', updated: '12-19 08:20' },
      { id: 5, course: '高等数学', title: '第 0 章 预备知识', done: true, source: '高数任务点', firstSeen: '12-18 09:10', updated: '12-19 21:02' },
      { id: 6, course: '数据结构', title: '实验一 链表', done: true, source: '数据结构任务点', firstSeen: '12-19 08:20', updated: '12-19 20:40' },
      { id: 7, course: '数据结构', title: '实验二 栈与队列', done: true, source: '数据结构任务点', firstSeen: '12-19 08:20', updated: '12-19 20:41' },
      { id: 8, course: '大学英语', title: '单元测验 1', done: true, source: '英语任务点', firstSeen: '12-17 10:00', updated: '12-18 19:30' }
    ],
    changes: [
      { time: '12-20 00:08', action: '任务点重新打开', course: '高等数学', name: '1.2 极限的定义', note: '之前是已完成，现在又变成未完成（可能要补交）' },
      { time: '12-20 00:08', action: '任务点已完成', course: '高等数学', name: '第 0 章 预备知识', note: '来自 高数任务点' },
      { time: '12-19 21:02', action: '新任务点', course: '高等数学', name: '1.3 连续与间断', note: '来自 高数任务点，还没完成' },
      { time: '12-19 08:20', action: '学习通接入', course: '', name: '', note: '首次记录 3 个任务点，之后只提醒新增、完成、部分完成和重开' }
    ]
  },
  settings: {
    library: 'D:\\课资库',
    semester: '2026春',
    schedule: { enabled: true, interval: 10, maxDepth: 3, checkWeb: true, skipTemp: true },
    behavior: { copyMode: 'copy', renameWithDate: false, notifyTray: true, debugSaveHtml: false }
  }
};

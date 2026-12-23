/* mock 数据：只做展示，不连真实接口；字段口径与本地接口同形（见 火花守护/README.md 的接口列表） */

const MOCK = {
  plan: {
    time: '20:00',
    enabled: false,
    catchUp: true,
    idleWait: 15,
    lastApplied: '12-18 04:10'
  },

  settings: {
    method: 'emoji',
    text: '续火花',
    waitMin: 8,
    waitMax: 15,
    idle: 15,
    autostart: false
  },

  targets: [
    { id: 't1', name: '小周', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 694, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't2', name: '阿洋', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 159, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't3', name: '小佩', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 73, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't4', name: '悠悠', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 65, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't5', name: '懒猫', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 6, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't6', name: '老韩', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 212, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't7', name: '小李', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 98, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't8', name: '大鹏', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 87, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't9', name: '浩子', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 76, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't10', name: '泽霖', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 64, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't11', name: '小雨', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 61, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't12', name: '阿珩', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 55, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't13', name: '梓萱', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 43, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't14', name: '小满', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 38, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't15', name: '民哲', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 33, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't16', name: '阿川', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 28, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't17', name: '鑫睿', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 24, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't18', name: '钊屹', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 21, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't19', name: '蒙蒙', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 19, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't20', name: '小天', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 17, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't21', name: '子航', kind: '好友', enabled: true, status: 'sent', content: '续火花表情', sparks: 14, lastSuccess: '2026-12-18', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 't22', name: '考研资料交流群', kind: '群聊', enabled: true, status: 'pending', content: '续火花表情', sparks: 90, lastSuccess: '2026-12-17', note: '今天还没发' }
  ],

  logs: [
    { id: 'l1', time: '12-18 04:15:10', method: '手动执行', object: '—', result: '中止', note: '成功 16 位；今日已发 2 位；待核对 1 位（已点击「续火花」表情，但 14 秒内没有在会话中确认到新气泡），为避免重复发送，程序不会自动重试' },
    { id: 'l2', time: '12-18 04:15:10', method: '手动执行', object: '—', result: '中止', note: '已点击「续火花」表情，但 14 秒内没有在会话中确认到新气泡' },
    { id: 'l3', time: '12-18 04:15:10', method: '手动执行', object: '小贾', result: '待核对', note: '已点击「续火花」表情，但 14 秒内没有在会话中确认到新气泡' },
    { id: 'l4', time: '12-18 04:14:39', method: '手动执行', object: '老耿', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l5', time: '12-18 04:14:21', method: '手动执行', object: '梦航', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l6', time: '12-18 04:14:05', method: '手动执行', object: '子航', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l7', time: '12-18 04:13:48', method: '手动执行', object: '小天', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l8', time: '12-18 04:13:29', method: '手动执行', object: '蒙蒙', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l9', time: '12-18 04:13:12', method: '手动执行', object: '钊屹', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l10', time: '12-18 04:12:54', method: '手动执行', object: '鑫睿', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l11', time: '12-18 04:12:35', method: '手动执行', object: '阿川', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l12', time: '12-18 04:12:16', method: '手动执行', object: '民哲', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l13', time: '12-18 04:11:59', method: '手动执行', object: '小满', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l14', time: '12-18 04:11:40', method: '手动执行', object: '梓萱', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l15', time: '12-18 04:11:24', method: '手动执行', object: '阿珩', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l16', time: '12-18 04:11:06', method: '手动执行', object: '小雨', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l17', time: '12-18 04:10:44', method: '手动执行', object: '泽霖', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l18', time: '12-18 04:10:27', method: '手动执行', object: '浩子', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l19', time: '12-18 04:10:11', method: '手动执行', object: '大鹏', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' },
    { id: 'l20', time: '12-18 04:09:58', method: '定时执行', object: '小周', result: '已续', note: '已发送「续火花」表情，并在会话中确认到新气泡' }
  ],

  lastRun: {
    title: '手动执行 · 成功 16 位；待核对 1 位，跳过已发 2 位，运行中止',
    at: '12-18 04:15:10',
    lines: [
      '成功 16 位；今日已发 2 位；待核对 1 位',
      '已点击「续火花」表情，但 14 秒内没有在会话中确认到新的消息气泡。为避免重复发送，程序不会自动重试。请手动打开该好友会话确认；若未发出，请手动补发或检查后重试。'
    ]
  }
};

window.MOCK = MOCK;

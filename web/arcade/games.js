// 游戏注册表 —— 新增一款游戏只改这里（见 arcade-design.md §5.3）
//
// 字段：
//   id           目录名 / 存储里的 game 键
//   name         显示名
//   tagline      一句话玩法
//   needsCamera  是否需要摄像头（v1 都带键盘兜底）
//   channels     用到的动作通道（仅用于展示/调试）
//   entry        游戏页相对路径
//   tint         CSS 变量名（coral / mint / gold / purple）
//   icon         emoji 图标

export const SCORING_VERSION = 'arcade-1.0';

export const GAMES = [
  {
    id: 'apple',
    name: '吃苹果',
    tagline: '张嘴咬住掉下来的苹果',
    needsCamera: true,
    channels: ['jaw'],
    entry: './apple/',
    tint: 'coral',
    icon: '🍎',
    scoreKey: 'apple',
  },
  {
    id: 'exercise',
    name: '面部操',
    tagline: '跟着提示做 6 个动作',
    needsCamera: true,
    channels: ['brow', 'smile', 'jaw', 'yaw', 'pitch', 'roll'],
    entry: './exercise/',
    tint: 'mint',
    icon: '🤸',
    scoreKey: 'exercise',
  },
  {
    id: 'dodge',
    name: '摇头赛车',
    tagline: '左右转头控制小车躲障碍',
    needsCamera: true,
    channels: ['yaw'],
    entry: './dodge/',
    tint: 'gold',
    icon: '🛞',
    scoreKey: 'dodge',
  },
  {
    id: 'blink',
    name: '眨眼接豆',
    tagline: '眨一下眼接住豆子',
    needsCamera: true,
    channels: ['leftBlink', 'rightBlink'],
    entry: './blink/',
    tint: 'purple',
    icon: '😉',
    scoreKey: 'blink',
  },
];

export function findGame(id) {
  return GAMES.find((g) => g.id === id) ?? null;
}

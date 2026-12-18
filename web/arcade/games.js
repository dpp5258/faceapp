// 游戏注册表 —— 新增一款游戏只改这里（见 arcade-design.md §5.3）
//
// 字段：
//   id           目录名 / 存储里的 game 键
//   name         显示名
//   tagline      一句话玩法
//   controls     可选的按键输入，省略时仅使用摄像头
//   channels     用到的动作通道（仅用于展示/调试）
//   entry        游戏页相对路径
//   tint         CSS 变量名（coral / mint / gold / purple）
//   icon         emoji 图标

// arcade-1.1（2026-12-17）：重新标定三款游戏的分数换算，系数集中在 shared/scoring.js
// ⚠️ 口径一变就升版本：旧口径（arcade-1.0）的成绩不再计入岛民积分（arcade-design.md §9.3）
export const SCORING_VERSION = 'arcade-1.1';

export const GAMES = [
  {
    id: 'apple',
    // ⚠️ 这一款**不用动作通道**：吃苹果是拿「嘴的位置」（关键点 61/291）去接苹果，
    //    跟 12-03 删掉的旧 features/eat_apple 算法一致 —— 不需要张嘴。
    //    （原 tagline 写「张嘴咬住掉下来的苹果」、channels 写 ['jaw']，与实现不符，已改）
    name: '吃苹果', place: '海边果园', coach: '小熊', length: '接住落果',
    tagline: '移动脸部，用嘴的位置接住落下的苹果。',
    controls: [['ArrowLeft', '向左'], ['ArrowRight', '向右']],
    needsCamera: true,
    channels: [],
    entry: './apple/',
    tint: 'coral',
    icon: '🍎',
    scoreKey: 'apple',
  },
  {
    id: 'exercise',
    name: '面部操', place: '表情训练馆', coach: '柯基', length: '6 个动作',
    tagline: '跟着提示做表情肌训练。三套课程：康复六动作（面神经康复 / 面肌训练）、面部瑜伽（外观保养 / 面颊提拉）、口面肌功能（口呼吸 / 吞咽 / 打鼾）。',
    needsCamera: true,
    // 表情肌六动作（面神经康复常规六动作）：brow / blink / nose / smile / puff / pucker
    channels: ['brow', 'blink', 'nose', 'smile', 'puff', 'pucker'],
    entry: './exercise/',
    tint: 'mint',
    icon: '🤸',
    scoreKey: 'exercise',
  },
  {
    id: 'dodge',
    name: '摇头赛车', place: '环岛赛车场', coach: '小狐狸', length: '45 秒',
    tagline: '左右转头控制小车，躲开石头，收集金币。',
    controls: [['ArrowLeft', '向左'], ['ArrowRight', '向右']],
    needsCamera: true,
    channels: ['yaw'],
    entry: './dodge/',
    tint: 'gold',
    icon: '🛞',
    scoreKey: 'dodge',
  },
  {
    id: 'blink',
    name: '眨眼接豆', place: '星光挑战屋', coach: '小兔', length: '30 秒',
    tagline: '豆子亮起时眨眼，把它接住。',
    controls: [['e', '眨眼']],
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

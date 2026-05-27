from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
from PyQt6.QtCore import QUrl, QSettings
import os
import random

class BGMManager:
    def __init__(self):
        self.player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.player.setAudioOutput(self.audio_output)
        
        # 设置音乐循环播放
        self.player.setLoops(-1)  # 无限循环
        
        # 音乐文件路径
        self.music_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'assets', 'music')
        self.music_files = self._get_music_files()
        self.current_track_index = 0
        
        # QSettings用于保存用户偏好
        self.settings = QSettings("FaceApp", "BGMMusic")
        
    def _get_music_files(self):
        """获取音乐文件列表"""
        if not os.path.exists(self.music_dir):
            os.makedirs(self.music_dir)
            return []
        
        music_files = []
        for file in os.listdir(self.music_dir):
            if file.lower().endswith(('.mp3', '.wav', '.ogg', '.flac')):
                music_files.append(os.path.join(self.music_dir, file))
        return music_files
    
    def is_enabled(self):
        """检查背景音乐是否启用"""
        return self.settings.value("bgm_enabled", True, type=bool)
    
    def set_enabled(self, enabled):
        """设置背景音乐是否启用"""
        self.settings.setValue("bgm_enabled", enabled)
        if enabled:
            self.play()
        else:
            self.pause()
    
    def play(self):
        """播放背景音乐"""
        if not self.is_enabled():
            return
            
        if self.music_files:
            # 随机选择一首音乐
            self.current_track_index = random.randint(0, len(self.music_files) - 1)
            music_file = self.music_files[self.current_track_index]
            self.player.setSource(QUrl.fromLocalFile(music_file))
            
            # 恢复音量设置
            volume = self.settings.value("bgm_volume", 50, type=int)
            self.set_volume(volume)
            
            self.player.play()
    
    def pause(self):
        """暂停播放"""
        self.player.pause()
    
    def stop(self):
        """停止播放"""
        self.player.stop()
    
    def set_volume(self, volume):
        """设置音量 (0-100)"""
        self.audio_output.setVolume(volume / 100.0)
        self.settings.setValue("bgm_volume", volume)
    
    def get_volume(self):
        """获取当前音量"""
        return self.settings.value("bgm_volume", 50, type=int)
    
    def toggle_playback(self):
        """切换播放/暂停状态"""
        if self.is_enabled():
            if self.player.isPlaying():
                self.pause()
                # 临时禁用，但不永久关闭
                self.settings.setValue("bgm_temp_disabled", True)
            else:
                self.settings.setValue("bgm_temp_disabled", False)
                self.play()
        else:
            self.set_enabled(True)
    
    def is_playing(self):
        """检查是否正在播放"""
        return self.player.isPlaying() and self.is_enabled()
    
    def next_track(self):
        """下一首音乐"""
        if self.music_files:
            self.current_track_index = (self.current_track_index + 1) % len(self.music_files)
            music_file = self.music_files[self.current_track_index]
            self.player.setSource(QUrl.fromLocalFile(music_file))
            self.player.play()
    
    def prev_track(self):
        """上一首音乐"""
        if self.music_files:
            self.current_track_index = (self.current_track_index - 1) % len(self.music_files)
            music_file = self.music_files[self.current_track_index]
            self.player.setSource(QUrl.fromLocalFile(music_file))
            self.player.play()
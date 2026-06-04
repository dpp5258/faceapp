"""面部识别子包 — 128维特征提取 + 余弦相似度匹配 + 防窥帧比对"""
from .encoder import extract_face_encoding
from .matcher import text_to_encoding, cosine_similarity, match_faces, find_similar_users
from .privacy_guard import PrivacyMatcher

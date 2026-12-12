# -*- coding: utf-8 -*-
"""
NoriTool — Codex 수정본 v4.0.7
========================================
핵심 동작과 UI를 하나의 파일로 합친 Codex 독립판입니다.
앞으로는 이 파일 하나만 교체하면 됩니다. config.json, monsters/ alerts/ items/
폴더, 아이콘 파일은 그대로 두세요.

실행: NoriTool_Codex.exe를 실행합니다. 기존 도구와 별도 폴더에 두세요.

규칙: 운영자 확인 팝업은 감지하면 정지 + 알림음만 울리고, 사용자가 직접 해결합니다.
      자동으로 풀거나 우회하는 기능은 없습니다. 마패·보안문자도 마찬가지입니다.
      패킷 캡처, 게임 변조, 탐지 회피 기능은 없습니다.

v3.1 전투 모드 (거북궁사 기준, 설정 서랍에서 끌 수 있음):
  기본 틀(바꾸지 않음): 맵 중앙으로 카메라 이동 -> 오프닝 -> 몬스터 찾아
  E·R 반복 -> 다음 부대 -> 퇴각 -> 포만감 게이지 확인/채움 -> 캐릭터와
  가까운 몹 우클릭. 세부 수치만 실측으로 고칩니다.
  전투 진입 -> 좌측 하단 미니맵의 상대 점 무리 개수로 부대 수 판정
  -> 미니맵 뷰포트(흰 사각형) 중심을 마름모(맵) 중앙에 맞추도록 카메라 이동
  -> 처음 순서(F1/1/Q/E 또는 E/F1/1/Q)는 커서를 맵 중앙에 두고 누르고,
     E·R 반복 단계부터는 뷰포트 중심을 몬스터 무리에 맞추며 커서를 무리 위에 둡니다.
     3부대까지:  F1 -> 1 -> Q -> E -> 몬스터 무리 위에서 E·R 반복
     4부대 이상: E -> F1 -> 1 -> Q -> 몬스터 무리 위에서 E·R 반복
  Q 입력 뒤 디버프가 적용될 시간을 둔 다음 공격 키를 보냅니다.
  마지막 잔몹 1마리만 남고 다른 목표가 없을 때 일정 시간 정체되면 퇴각합니다.
  필드 포만감은 게이지가 약 10% 남았을 때 미리 채웁니다.
  목표 무리 주변의 HP 바(빨간색 -> 피해 입으면 흰색으로 바뀌어 사라짐)가
  연속 확인에서 없어지면 다 죽은 것으로 보고 다음 무리로 커서를 옮깁니다.
  키를 누르기 전마다 전투 화면인지 다시 확인하고, 필드로 돌아오면 즉시 멈춥니다.
  판정이 안 되면(0부대 등) 스턴 우선인 4부대 이상 순서로 폴백하고 로그에 남깁니다.
  전투 모드를 끄면 기존 반자사 동작(전투 진입 시 1 -> h)으로 돌아갑니다.
"""
import ctypes
import queue
import sys
import threading
import time
import traceback
import tkinter as tk
import winsound

"""
거상 개인서버 테스트용 - 몬스터 찾아서 우클릭 프로그램

설치 (명령 프롬프트):
    pip install opencv-python numpy mss pyautogui pygetwindow
    # keyboard 패키지는 이제 선택 사항입니다. 게이지 키 입력은 스캔 코드 SendInput을
    # 먼저 쓰고, 실패하면 VK SendInput -> keyboard 패키지 -> pyautogui 순으로 대신 누릅니다.

사용법:
    1) 이 파일과 같은 폴더에 monsters 폴더가 자동으로 만들어집니다.
    2) 게임을 창 모드로 켜고, 마우스를 몬스터 위에 올린 채 F7 을 누르면
       그 주변이 템플릿 이미지로 저장됩니다. (몬스터마다 여러 장 저장 추천)
    3) F8 = 시작/정지, F9 = 프로그램 종료, F10 = 탐지 결과 debug.png 저장
    4) 반드시 관리자 권한으로 실행해야 게임 창에 클릭이 먹힙니다.
    5) 마우스를 화면 왼쪽 위 모서리로 급히 던지면 pyautogui 비상정지가 걸립니다.
"""
import ctypes
import glob
import json
import logging
import logging.handlers
import os
import random
import sys
import threading
import time

try:
    import cv2
    import mss
    import numpy as np
    import pyautogui
    import pygetwindow as gw
except ImportError as e:
    # pyw(콘솔 없음)에서는 print/input이 안 보이므로 메시지 창으로 알린다.
    msg = (f"필요한 패키지가 없습니다: {e}\n\n"
           "명령 프롬프트에서 아래 명령을 실행한 뒤 다시 켜세요.\n"
           "py -3 -m pip install opencv-python numpy mss pyautogui pygetwindow")
    try:
        ctypes.windll.user32.MessageBoxW(0, msg, "NoriTool", 0x10)
    except Exception:
        print(msg)
    raise SystemExit

try:
    import keyboard  # 선택 사항: SendInput이 실패할 때만 대신 씁니다.
except Exception:
    keyboard = None

# ---------------- 설정 ----------------
VERSION = "v4.0.7"               # Codex 수정본: 포만감 10% 선제 보충
AUTO_UPDATE = True               # 시작할 때 Codex 전용 GitHub Release에서 새 버전을 확인 (config.json에서 끌 수 있음)
AUTO_START = False                # v3.7 원클릭: 켜면 자동으로 사냥 시작 (config.json에서 끌 수 있음)
UPDATE_REPOSITORY = "ekzm0230-png/noritool-codex"  # Codex 전용 중립 저장소
UPDATE_ASSET_NAME = "NoriTool-Codex-Update.zip"
WINDOW_TITLE = "Gersang"       # 창 제목에 이 글자가 들어 있으면 대상 창
TEMPLATE_DIR = "monsters"      # 몬스터 템플릿 이미지 폴더
TARGET_NAME = "거북궁사"        # 이 이름으로 시작하는 템플릿만 사용 (거북궁사_1.png, 거북궁사_2.png ...)
THRESHOLD = 0.60               # v3.8.0 실화면 측정: 절반 해상도 매칭+실화면 템플릿 기준 (이름표 확인으로 오클릭 방지)
# 창 크기 대비 제외 비율 (왼쪽, 위, 오른쪽, 아래) - 메뉴/채팅창/상태창 영역 제외
ROI_RATIO = (0.00, 0.10, 0.00, 0.22)
SCAN_INTERVAL = 0.05           # v3.8.0 탐색 주기 단축
SAME_SPOT_COOLDOWN = 0.8       # 같은 자리 재클릭 방지 시간(초)
SAME_SPOT_RADIUS = 40          # 같은 자리로 보는 반경(px)
CLICK_JITTER = 4               # 클릭 좌표 무작위 오차(px)
TEMPLATE_W, TEMPLATE_H = 50, 40  # F7 으로 저장할 템플릿 크기 (몬스터 몸통만 들어가게 작게)
TEMPLATE_SCALES = (0.6, 0.75, 0.9, 1.05, 1.2, 1.35, 1.5, 1.65, 1.8, 2.0)  # v3.7.3 다중 스케일 매칭 배율 (창 크기가 달라도 탐지)

# 좌측 하단 게이지 감시 (창 크기 대비 비율: 왼쪽, 위, 오른쪽, 아래)
GAUGE_ROI_RATIO = (0.06, 0.855, 0.22, 0.905)  # v3.7.7 diag5 실측 바(91~169,695~702) 포함하게 확대
GAUGE_GREEN_MIN = 20           # 초록 픽셀이 이 수보다 적으면 게이지가 없어진 것으로 판단
GAUGE_LOW_THRESHOLD_PX = 80   # 1024x768 기준: 채워진 샘플 784px의 약 10%에서 선제 보충
GAUGE_KEYS = ("alt", "1")      # 게이지가 없어지면 누를 키 조합
GAUGE_KEY_METHOD = "scancode"  # v2.2: 키를 보내는 방법. "scancode"(기본) / "vk" / "keyboard" / "pyautogui".
                               # 게임이 DirectInput/하드웨어 스캔 코드를 읽으면 가상 키(VK)만으로는
                               # 입력이 안 닿는다. 스캔 코드는 실제 키보드와 같은 하드웨어 코드를 보낸다.
                               # config.json에서 바꿀 수 있다. 한 번이라도 실패하면 아래 폴백이 순서대로 시도된다.
GAUGE_PRESS_COUNT = 10         # 키 조합을 누르는 횟수
GAUGE_PRESS_HOLD = 0.08        # 한 번 누르고 있는 시간(초) - 너무 짧으면 게임이 키 입력을 놓침
GAUGE_PRESS_GAP = 0.15         # 한 번 누른 뒤 쉬는 시간(초) - 너무 짧으면 게임이 키 입력을 놓침
GAUGE_MIN_INTERVAL = 3.0       # 키 입력 사이 최소 간격(초)
GAUGE_FIRE_WITHOUT_ARM = True  # True: 시작할 때부터 게이지가 없어도 바로 채움 / False: 게이지를 한 번 확인한 뒤에만
GAUGE_MAX_RETRY = 3            # 연속으로 눌러도 게이지가 안 차면 이 횟수 뒤 잠시 멈춤(키 입력이 안 먹히는 경우 방지)
GAUGE_RETRY_COOLDOWN = 60.0    # v2.1: GAUGE_MAX_RETRY에 도달한 뒤 다시 시도하기까지 기다리는 시간(초).
                               # 예전에는 이 뒤로 영원히 안 눌렀습니다. 이제 쿨다운이 지나면 실패 횟수를
                               # 0으로 되돌리고 다시 누릅니다. 게이지가 계속 비어 있으면 절대 포기하지 않습니다.
GAUGE_ACTIVATE_RETRIES = 3     # v2.4: 창을 앞으로 가져올 때 재시도 횟수. SetForegroundWindow가
                               # 한 번에 안 될 때(포그라운드 잠금) AttachThreadInput으로 다시 시도합니다.
GAUGE_ACTIVATE_WAIT = 0.35     # v2.4: 창 활성화 시도 뒤 포그라운드 확인까지 기다리는 시간(초)
GAUGE_VERIFY_AFTER_PRESS = True  # v2.6: 10번 누른 뒤 게이지가 실제로 찼는지 다시 캡처해 확인합니다.
                               # "눌렀는데 찼는지 확인하세요"가 아니라 "초록 N개 -> 찼습니다/아직 빔"을 로그에 남깁니다.
GAUGE_VERIFY_WAIT = 0.5        # v2.6: 누른 뒤 채움 확인 캡처까지 기다리는 시간(초). 음식 먹는 동작이
                               # 바로 반영되지 않을 수 있어 0.5초를 둡니다.
GAUGE_HSV_LOW = (35, 60, 60)  # v3.7.7 실측 HSV H43~46 S174 V144~199, 어두워져도 잡게 하한 완화   # 게이지 초록색으로 보는 HSV 하한 (F6 진단에서 같이 표시)
GAUGE_HSV_HIGH = (90, 255, 255)  # 게이지 초록색으로 보는 HSV 상한
GAUGE_EMPTY_CONFIRM = 3        # v3.8.2 빈 게이지를 연속 이 횟수 확인한 뒤에만 채움 (가림/캡처 순간 오판 방지)
GAUGE_EMPTY_CONFIRM_SEC = 2.0  # v3.8.2 첫 빈 판정 뒤 최소 이 시간 지나야 채움
GAUGE_AFTER_BATTLE_CONFIRM = 3    # v4.0.1 전투 직후 빈 게이지는 연속 이 횟수 확인 (전환 화면 오판 방지)
GAUGE_AFTER_BATTLE_CONFIRM_SEC = 0.30  # v4.0.1 전투 직후 첫 빈 판정 뒤 최소 확인 시간(초)
FIELD_CLICK_WAIT_SEC = 2.2     # v3.8.5 우클릭 후 전투 진입 대기 (diag11: 3.5초 대기가 5회 반복돼 느렸음)
FIELD_PENDING_MAX_SEC = 3.5    # v3.9.9 이동 중이어도 클릭 후 최대 대기. diag16에서 화면 변화만으로 8초까지 늘어 색적이 멈췄음
FIELD_MOTION_THRESHOLD = 1.2   # v3.9.9 이동 연장 기준. 몬스터 애니메이션 같은 작은 변화로는 연장하지 않음

# 탐지 방식: "color" = 흰 덩어리(석사자)를 색으로 찾기 (움직이는 몬스터용), "template" = 템플릿 매칭
MODE = "template"
COLOR_ROI_RATIO = (0.06, 0.06, 0.05, 0.18)  # 탐색 범위: 가장자리 UI만 제외 (값이 작을수록 넓어짐)
COLOR_V_MIN = 170              # 밝기가 이 값 이상이면 흰색 후보
COLOR_S_MAX = 60               # 채도가 이 값 이하면 흰색 후보
BLOB_W = (24, 160)             # 덩어리 가로 크기 범위(px)
BLOB_H = (22, 120)             # 덩어리 세로 크기 범위(px) - 이름 글씨(높이 약 14px)는 걸러짐
BLOB_MAX_RATIO = 2.6           # 가로/세로 비율 상한 - 납작한 글씨(캐릭터 이름 등)를 걸러냄
MAX_TRIES_PER_SCAN = 4         # 한 번 탐색에서 후보를 최대 몇 개까지 시도할지
FAIL_COOLDOWN = 1.5            # 이름표가 없던 자리를 다시 시도하지 않는 시간(초)
FAIL_RADIUS = 50               # 같은 자리로 보는 반경(px)

# 마우스 동작 속도 (너무 빠르면 게임이 이동/클릭을 놓치므로 놓치면 값을 키우세요)
MOVE_STEPS = 3                 # 마우스를 몇 번에 나눠 옮길지
PRE_HOVER_DELAY = (0.02, 0.04) # 이동 후 이름표 뜰 때까지 기다리는 시간(초)
VERIFY_DELAY = 0.03            # 이름표 확인 전 대기(초)
CLICK_HOLD = (0.03, 0.06)      # 우클릭을 누르고 있는 시간(초)

# 불길에 싸인 몬스터(이미 전투 중)는 건너뛰고 바로 다른 몬스터로 넘어감
FIRE_SKIP = True
FIRE_MARGIN = 14               # 덩어리 주변 몇 px까지 불길을 볼지
FIRE_MIN = 30                  # 굵은(글씨가 아닌) 불길 픽셀이 이 수 이상이면 전투 중으로 판단
FIRE_LOW, FIRE_HIGH = (0, 130, 190), (32, 255, 255)  # 불길 색 범위 (HSV)

# 선조의 영혼석(조선) 획득 감지: 전투 화면 상단 중앙부에 뜨는 아이콘을 찾으면
# 획득창이 뜰 때마다 ITEM_PER_DROP 개씩 센다. (v2.3: 개수는 추정치입니다.
# 아이콘 오른쪽 아래 숫자를 직접 읽는 OCR은 아직 안 했습니다.)
# 주의: 감지 대상은 획득창 맨 왼쪽 아이콘이 아니라 전투 화면 상단 중앙에 뜨는
# 아이콘입니다. 인벤토리에 있는 파란 수정 아이콘("선조의 영혼석(조선)")은
# 템플릿 저장용 참고일 뿐, 감지는 전투 화면 상단 중앙에서만 합니다.
ITEM_DIR = "items"             # 아이콘 이미지 폴더 (F3 으로 저장)
ITEM_ROI_RATIO = (0.30, 0.00, 0.30, 0.70)  # v2.3: 영혼석 아이콘을 찾을 영역
                               # (창 비율: 왼쪽, 위, 오른쪽, 아래 제외 -> 가로 30~70%, 세로 0~30%,
                               #  전투 화면 상단 중앙부만 봅니다. 전체 화면을 보면 필드·채팅의
                               #  비슷한 파란 아이콘까지 걸려 오인식·유사도 하락의 원인이 됩니다.)
ITEM_THRESHOLD = 0.75          # 아이콘으로 판단하는 유사도 기준 (v2.3: 0.80 -> 0.75, 오인식이 늘면 GUI 슬라이더로 올리세요)
ITEM_HIGH_SCORE = 0.90         # v2.3: 유사도가 이 이상이면 1회 감지만으로 바로 획득으로 인정 (연속 2회 기다리지 않음)
ITEM_DEBUG_LOW = 0.55          # v2.3: 최고 유사도가 이 값 이상이고 기준 미만이면 근접 실패로 로그 + item_debug.png 저장
ITEM_W, ITEM_H = 40, 40        # F3 으로 저장할 아이콘 크기 (마우스 중심, 숫자 부분은 빼고 아이콘만)
ITEM_PER_DROP = 20             # 획득창이 한 번 뜰 때 늘어나는 개수 (추정치)

# 전투 화면 감지: 전투에 들어가면 배경이 까맣게 바뀌므로 검은 픽셀 비율로 판단
BATTLE_ROI_RATIO = (0.0, 0.08, 1.0, 0.78)  # 검정 비율을 볼 영역 (왼쪽, 위, 오른쪽, 아래)
BATTLE_BLACK_V = 25            # 밝기가 이 값보다 낮으면 검정으로 계산
BATTLE_BLACK_RATIO = 0.25      # 영역의 검정 비율이 이 이상이면 전투 화면으로 판단
BATTLE_BLACK_EXIT_RATIO = 0.18  # v3.8.6 전투 중 유지 하한: 맵 중간 이동 후 검정이 27%->기준 아래로 떨어져 필드로 오판(diag12) 방지
BATTLE_EXIT_CONFIRM_SEC = 0.75    # v4.0.1 검정이 낮아도 이 시간 지속돼야 필드 복귀 확정 (카메라 이동 중 지형이 화면을 채우는 프레임 방지)
BATTLE_EXIT_GAUGE_CONFIRM_SEC = 0.20  # v4.0.1 필드 게이지가 보이면 강한 필드 증거라 짧게 확정
BATTLE_ENTRY_CONFIRM_FRAMES = 2   # v4.0.2 진입은 연속 프레임 확인
BATTLE_ENTRY_PENDING_BLACK_RATIO = 0.18  # v4.0.4 우클릭 후 대기 중 검정 하한(diag14 전투 22%, diag18 필드 10%)
BATTLE_EXIT_CONFIRM_FRAMES = 3    # v4.0.2 종료는 시간+연속 프레임 모두 확인
BATTLE_EVIDENCE_LOG_SEC = 2.0     # v4.0.2 불확실 구간 판정 근거 로그 간격
HP_TARGET_CONFIRM_FRAMES = 2      # v4.0.2 부대 수 변경은 연속 같은 값일 때만 반영
HP_UI_EXCLUDE_RATIO = (0.09, 0.11)  # v4.0.2 좌상단 UI(턴 표시 등) HP바 후보 제외 영역
MINIMAP_MAX_CLUSTER_PX = 420      # v4.0.2 지형 덩어리 상한(1024 기준 면적 스케일)
MINIMAP_MIN_CLUSTER_FILL = 0.025  # v4.0.2 큰 bbox에 점이 흩어진 지형/장식 제외
MINIMAP_MAX_CLUSTER_ASPECT = 7.0  # v4.0.2 선/테두리형 무리 제외
BATTLE_ENTRY_KEYS = ("1", "h")  # v2.8: 전투에 들어가면 순서대로 누르는 키
BATTLE_ENTRY_DELAY = 1.0     # v2.9: 전투 진입 키 사이 간격(초). 0.3초는 전투 화면이 준비되기 전에 h가 가서 안 먹혔습니다.
BATTLE_KEY_HOLD = 0.05
BATTLE_KEY_METHOD = "scancode"  # v3.9.6 scancode/vk/both 선택 (SendInput 성공 반환만으로 게임 수신 보장 안 됨)       # v3.8.9 키기록 실측 누름 약 0.06초       # v2.9: 전투 진입 키 누름 시간(초)
BATTLE_RESUME_DELAY = 1.0      # 필드로 돌아온 뒤 재개까지 기다리는 시간(초)

# ---- v3.0 전투 모드 ----
# 키 세팅 (사용자 확정): Q=주박 디버프, W=해당 없음, E=각뇌공 뇌전주,
# F1=청룡부 터트리는 용도의 굉뇌, R=짭호선 스킬. 아래 순서가 이 세팅 기준입니다.
BATTLE_MODE = True             # True: 전투 모드 / False: 기존 반자사(전투 진입 시 1 -> h)

# ---- v3.5 창별 프로필 ----
# 창마다 사냥터 프로필을 따로 지정한다. 예: 창 #1 거북궁사(본캐 전투 모드),
# 창 #2·#3 석사자(반자사). 엔진은 한 스레드가 창을 순서대로 처리하므로,
# 각 창을 처리하기 직전에 그 창 프로필 값을 전역에 적용한다 (키 입력 충돌 방지).
PROFILE_DEFS = {
    "거북궁사": {"TARGET_NAME": "거북궁사", "MODE": "template", "BATTLE_MODE": True},
    "석사자": {"TARGET_NAME": "석사자", "MODE": "color+template", "BATTLE_MODE": False},
}
# 창 번호(0부터)별 프로필. GUI 창 카드에서 바꾸면 config.json에 저장된다.
WINDOW_PROFILES = ["거북궁사", "석사자", "석사자", "석사자"]
STUCK_ALERT_MIN = 10           # v3.5: 이 시간(분) 동안 클릭이 없으면 멈춘 것으로 보고 알림 (0=끔)
BANJASA_BATTLE_MAX_SEC = 120   # v3.5.1: 반자사 전투가 이보다 길면 세팅 문제로 보고 알림 (0=끔)
# 미니맵 영역 (창 비율: 왼쪽, 위, 오른쪽, 아래 — 절대 비율입니다. 다른 ROI의
# "제외 비율" 방식과 다릅니다.) 공개 스크린샷 1024x768에서 미니맵 마름모가
# 약 x 35~215, y 650~750 이라 그 비율을 기본값으로 잡았습니다.
# 해상도·창 크기가 다르면 F6 진단(minimap_debug.png)으로 보고 조정하세요.
MINIMAP_ROI_RATIO = (0.005, 0.830, 0.245, 0.985)  # v3.7.5 실전투 화면(1030x797) 실측: 패널 전체
# 점 색 (RGB 순서로 적습니다. 화면 캡처는 BGR이라 코드에서 뒤집어 비교합니다.)
# 상대 점: 공개 스크린샷에서 노란색 / 어두운 파란색, 유튜브 영상에서는 흰색에
# 가깝게 보였습니다. 아군 점: 청록색. 아군 색에 더 가까운 픽셀은 상대 점에서
# 제외합니다 (아군 무리 제외 방법 = 색 구분). 흰색은 미니맵의 흰 사각형
# (현재 화면 표시) 테두리와 겹칠 수 있어, 너무 큰 무리는 아래 크기 상한으로 버립니다.
MINIMAP_ENEMY_COLORS = [(135, 116, 20), (199, 171, 84), (246, 201, 131), (211, 155, 124), (247, 199, 128), (124, 68, 52), (100, 52, 40), (151, 56, 36), (243, 223, 179), (255, 255, 255)]  # v3.8.3 diag6/8/10 실측: 부대마다 점 색이 다름(올리브/살구/크림/갈색/적갈색)
MINIMAP_ALLY_COLORS = [(80, 116, 112), (68, 96, 104), (56, 72, 104), (87, 140, 138), (69, 97, 104), (112, 155, 155), (72, 112, 112)]  # v3.8.3 diag6/8 실측 청록 계열 추가
MINIMAP_COLOR_TOL = 45         # 점 색으로 인정할 색 거리 상한 (RGB 유클리드 거리)
MINIMAP_CLUSTER_GAP = 10       # 점 사이 거리가 이 px(창 너비 1024 기준) 이내면 같은 부대 무리
MINIMAP_MIN_CLUSTER_PX = 6     # 무리로 인정할 최소 점 픽셀 수 (점 1개가 약 2x2px)
MINIMAP_MAX_CLUSTER_W = 0.35   # 무리 가로 크기가 미니맵 너비의 이 비율을 넘으면 버림 (흰 사각형 테두리 등)
MINIMAP_MAX_CLUSTER_H = 0.45   # 무리 세로 크기가 미니맵 높이의 이 비율을 넘으면 버림
MINIMAP_LINE_MIN = 20          # 흰 픽셀이 가로/세로로 이 길이(창 너비 1024 기준) 이상 이어지면
                               # 점이 아니라 흰 사각형(현재 화면 표시) 테두리로 보고 제외
BATTLE_JUDGE_DELAY = 0.0      # v4.0.1 전투 확정(2주기) 즉시 판정. 추가 대기는 오프닝만 늦춤
BATTLE_PAN_WAIT = 0.4         # v3.7.6 화면 이동 후 재판정 대기(초)
BATTLE_PAN_ARROW_HOLD = 0.18  # v3.8.5 방향키 짧은 펄스 기본 시간(초). diag11에서 1.2초 이동이 반대쪽으로 튀어 진동
# v3.8.7 카메라 중앙 맞추기: diag13에서 목표 (0.23,0.23)이 가장자리에 머문 채
# R·E만 17초 반복됐습니다. 이동 전 목표 (0.05,0.08)이 left+up 0.25초 뒤
# (0.23,0.23)으로 옮겨진 실측으로 방향키 속도를 잡고, 목표가 화면 중앙에서
# 벗어난 만큼 비례해 누른 뒤 재판정합니다 (한 번에 다 가지 않게 게인 0.9).
BATTLE_CENTER_TOLERANCE = (0.14, 0.12)  # 목표가 중앙(BATTLE_CURSOR_RATIO)에서 이 안이면 이동 안 함 (x, y 비율)
BATTLE_PAN_SPEED = (1.50, 1.30)         # 카메라 이동 계획용 속도(교차검증 v4.0.0). 실측(아래)보다 크게 잡아
                                        # 한 번 이동량을 줄입니다: 실제 이동은 오차의 x약0.66/y약0.83이라
                                        # 과이동으로 반대쪽 가장자리에 튀지 않고, 부족분은 재판정 후 추가 이동
BATTLE_PAN_SPEED_MEASURED = (1.10, 1.20)  # diag16 로그 실측 본화면 속도. 이동 뒤 목표 위치 예측(커서)에만 씀
VIEWPORT_PAN_SPEED = (2.55, 1.50)       # 방향키 1초당 뷰포트 크기 단위 이동량. diag16 오차 변화 실측 x2.51~2.65, y1.42~1.58
BATTLE_PAN_GAIN = 0.9                   # 계산 이동량의 90%만 이동 (과이동 진동 방지, 부족하면 재판정 후 추가 이동)
BATTLE_PAN_MAX_HOLD = 0.75              # 한 번에 누르는 최대 시간(초)
BATTLE_PAN_MIN_HOLD = 0.08              # 중앙 허용범위 밖이면 최소 이만큼은 누름(초)
BATTLE_CENTER_PAN_TRIES = 3             # 오프닝 전 목표를 중앙으로 맞추는 최대 재판정 횟수
BATTLE_PAN_STREAK_MAX = 4               # R·E 중 연속 카메라 이동 상한 (변환 오류 시 계속 밀려나는 것 방지)
# v3.9.0 뷰포트 폐루프 정렬 (사용자 제안): 미니맵 흰 사각형(뷰포트) 중심과
# 몬스터 무리 중심의 차이를 직접 재고, 방향키로 조금 이동 -> 바로 재측정 ->
# 뷰포트 중심이 무리에 맞을 때까지 반복합니다. 본화면 비율 환산을 거치지 않아
# 변환 오차가 누적되지 않습니다. 정렬은 0.25초 이내가 목표라 재측정 간격은
# 0.05초, 한 번 이동은 오차의 90%까지(상한 0.20초). 판정 실측 약 0.02~0.03초라
# 체크+이동 합쳐 0.25초 안에 오프닝으로 넘어가고, 남은 오차는 반복 중 계속 맞춥니다.
VIEWPORT_ALIGN_TOLERANCE = (0.18, 0.18)  # 뷰포트 크기 단위 허용 오차 (x, y). 이 안이면 정렬 완료
VIEWPORT_ALIGN_GAIN = 0.90               # 오차 대비 한 번에 이동할 비율 (부호가 뒤집히면 절반으로 줄임)
VIEWPORT_ALIGN_MAX_HOLD = 0.20           # 한 번에 누르는 최대 시간(초). v4.0.0 교차검증으로 0.35에서 복구(과이동 방지, 재판정 반복)
VIEWPORT_ALIGN_MIN_HOLD = 0.06           # 허용범위 밖이면 최소 이만큼은 누름(초)
VIEWPORT_ALIGN_TRIES = 12                 # 정렬 최대 재측정 횟수 (넘으면 그대로 진행)
VIEWPORT_ALIGN_WAIT = 0.14               # 이동 후 카메라 정지·렌더 반영 대기(초). 0.05초는 진동 유발
BATTLE_CENTER_PAN_WAIT = 0.06            # v4.0.1 오프닝 전 맵 중앙 재판정 대기. 뷰포트만 다시 재므로 짧게
VIEWPORT_ALIGN_BUDGET_SEC = 0.25         # 정렬 전체 시간 상한(초). 넘으면 오프닝으로 진행
BATTLE_CURSOR_RATIO = (0.50, 0.45)  # 커서를 둘 맵 중앙 위치 (창 비율 x, y)
BATTLE_SEQ_SMALL = ("f1", "1", "q", "e")  # v3.8.9 사용자 키기록 실측: F1 -> 1 -> Q -> E
BATTLE_SEQ_LARGE = ("e", "f1", "1", "q")  # 4부대 이상: 뇌전주 먼저, 이후 실측 순서(F1->1->Q)
BATTLE_UNIT_KEY = "1"          # 순서 뒤에 누르는 부대 번호 키
BATTLE_REPEAT_KEYS = ("e", "r")  # v3.8.9 키기록 실측: 오프닝 뒤 E -> R -> E -> R 반복
BATTLE_REPEAT_INTERVAL = 0.12  # v3.8.9 키기록 실측 중앙값 0.117초
BATTLE_OPEN_KEY_GAP = 0.12     # v3.8.9 키기록 실측 F1/1/Q/E 간격 0.114~0.125초
BATTLE_Q_DEBUFF_DELAY = 0.45   # Q 디버프가 적용된 뒤 공격하도록 추가 대기
BATTLE_MAX_TIME = 180.0        # 전투 모드 안전 상한(초). 넘으면 키 입력을 멈추고 경고 (필드 복귀까지 대기)

# ---- v3.1 목표 무리 추적 (미니맵 위치 -> 본화면 커서 + HP 바) ----
# 변환 방식: 미니맵 흰 사각형(현재 화면에 보이는 범위, 뷰포트) 안에서 무리 중심이
# 어디쯤인지(u, v 비율)를 구해, 본화면 전투 영역(BATTLE_VIEW_RATIO)의 같은 비율
# 지점으로 환산합니다. 뷰포트를 못 찾으면 미니맵 마름모 전체를 기준으로 환산합니다.
# 한계: 미니맵은 등각 투영이라 선형 환산은 근사입니다. 무리가 움직이거나 뷰포트가
# 화면과 어긋나면 커서가 몬스터 옆을 가리킬 수 있어, 아래 오프셋/스케일로 보정하고
# HP 바 검출 영역을 넓게 잡아 오차를 흡수합니다. 실전 캡처(F6 battle_debug.png)로
# 목표 표시가 몬스터 무리 위에 오는지 확인해 보정하세요.
BATTLE_VIEW_RATIO = (0.0, 0.05, 1.0, 0.85)  # 뷰포트 비율을 펼칠 본화면 영역 (왼쪽, 위, 오른쪽, 아래)
TARGET_OFFSET_RATIO = (0.0, 0.0)  # 환산한 커서 위치 보정 오프셋 (창 비율 x, y)
TARGET_SCALE = (1.0, 1.0)         # 환산 배율 보정 (맵 중앙 기준 x, y 배율)
TARGET_TRACK_INTERVAL = 1.0       # R·E 반복 중 미니맵 재판정 + HP 바 확인 주기(초)
TARGET_CURSOR_CLAMP = (0.05, 0.08, 0.95, 0.80)  # 커서 비율 허용 범위 (왼쪽, 위, 오른쪽, 아래).
                                  # 무리가 뷰포트 밖이면 이 범위 가장자리 방향에 커서를 둡니다.
# HP 바: 몬스터 위에 뜨는 가로 막대. 빨간색에서 피해를 입을수록 흰색으로 바뀌어
# 없어집니다. 빨간 부분 규칙: R이 HP_RED_MIN_R 이상이고 G/B보다 HP_RED_DOMINANCE 이상 큼.
# 흰 부분 규칙: 가장 어두운 채널이 HP_WHITE_MIN 이상이고 채널 차이가 HP_WHITE_MAX_SPREAD 이하.
HP_RED_MIN_R = 150
HP_RED_DOMINANCE = 70
HP_WHITE_MIN = 190            # v3.2: 영상 실측 흰 부분 (214,203,206)까지 인정
HP_WHITE_MAX_SPREAD = 45
HP_BAR_MIN_LEN = 12            # HP 바 가로줄로 인정할 최소 길이(px, 창 너비 1024 기준)
HP_BAR_MAX_LEN = 175           # 이보다 긴 가로줄은 HP 바가 아님 (지형/UI 흰 면 등)
                               # v3.2: 거북궁사 영상 3개 실측 HP 바 전체 길이는 창 너비의
                               # 약 0.11~0.14배(1024 기준 115~145px)라 v3.1 상한 90으로는
                               # 온전한 HP 바가 버려졌습니다. 상한을 175로 올렸습니다.
HP_BAR_MAX_THICK = 8           # HP 바 세로 두께 상한(px, 창 너비 1024 기준). 두꺼운 덩어리는 제외
HP_SEARCH_RADIUS_RATIO = (0.20, 0.22)  # 목표 무리 중심 기준 HP 바를 찾을 반경 (창 비율 x, y)
HP_ALIVE_MIN_PX = 24           # 목표 영역 HP 바 픽셀(빨강+흰 막대)이 이 이상이면 살아 있음 (1024 기준, 면적 스케일)
HP_DEAD_CONFIRM = 3            # HP 바가 연속 이 횟수 확인에서 없으면 무리가 죽은 것으로 보고 다음 무리로 이동
HP_NO_BAR_CONFIRM = 6          # 처음부터 HP 바를 못 찾은 채 연속 이 횟수가 되면 다음 무리/중앙으로 이동
                               # (변환 오차·색 불일치로 한 무리에 영원히 머무는 것을 방지)
# ---- v3.7.5 본화면 직접 타겟팅 (미니맵 판정 실패 폴백) ----
# 실전투 화면 실측(1030x797): 몬스터 HP 바는 길이 약 98px, 두께 약 6px,
# 빨간 픽셀 약 588개로 지형의 짧은 붉은 줄(길이 20px 안팎)과 뚜렷이 구분됩니다.
BATTLE_SCREEN_TARGET = True    # 미니맵이 실패해도 본화면 HP 바/템플릿으로 무리를 직접 찾기
BATTLE_JUDGE_RETRIES = 2       # 목표를 하나도 못 찾으면 처음 순서를 미루고 재판정할 횟수
BATTLE_FAST_RETREAT = True     # 강제/조기 퇴각 ESC 허용 (v4.0.0: 전투 종료 감지 시에는 ESC 없이 필드 복귀 대기)
BATTLE_RETREAT_KEY = "esc"     # 빠른 퇴각 키
BATTLE_RETREAT_COUNT = 2       # 빠르게 두 번
BATTLE_RETREAT_GAP = 0.15      # 두 번 사이 간격(초)
BATTLE_EARLY_RETREAT = True    # v3.7.8 큰 무리가 1~2마리만 남으면 포기하고 조기 퇴각
BATTLE_EARLY_RETREAT_MAX_LEFT = 1   # 마지막 잔몹 1마리만 남았을 때 조기 퇴각 후보
BATTLE_EARLY_RETREAT_WAIT_SEC = 3.0 # 그 상태로 이 시간 안에 안 죽으면 ESC x2
BATTLE_EARLY_RETREAT_MIN_START_BARS = 4  # 시작/최대 HP 바가 이 이상일 때만 (처음부터 소수 제외)
BATTLE_EARLY_RETREAT_MIN_START_UNITS = 2 # 또는 시작 부대 수가 이 이상일 때만
BATTLE_EARLY_RETREAT_MAX_WHITE_RATIO = 0.20  # 남은 바 흰색(피해) 비율이 이 이하일 때만
# v3.9.2 마나 소모 퇴각: 부대가 많으면 1번 캐릭터 마나가 바닥나 스킬이
# 안 써짐(사용자). 전투 우측 상단 캐릭터 정보창 실측(1030x797):
# HP 바 주황 (158,64,26) x851~950 y45~49, MP 바 청회색 (90,113,148)
# 같은 x, y60~64, 길이 100px. 정보창이 있을 때(HP 바 검출)만 판단하고,
# MP 픽셀이 최대치의 5% 이하로 연속 확인되면 ESC x2 퇴각합니다.
BATTLE_MANA_RETREAT = True
BATTLE_MANA_MIN_RATIO = 0.05   # MP 바가 이 비율 이하이면 바닥으로 봄
BATTLE_MANA_CONFIRM = 3        # 연속 이 횟수 확인 후 퇴각 (오판 방지)
# 스킬 범위 밖이라 거의 안 맞은 잔존으로 보고 조기 퇴각. 이미 많이 깎였으면 끝까지 잡음
HP_TARGET_MIN_LEN_RATIO = 0.045  # 목표 HP 바로 인정할 최소 길이 (창 너비 비율)
HP_TARGET_MIN_PX = 120         # 목표 HP 바 최소 픽셀(빨강+흰, 창 너비 1024 기준 면적 스케일)
HP_TARGET_CURSOR_DY = 0.0      # v4.0.0 교차검증: R·E 커서는 목표 HP바 중심에 둠 (아래로 내리지 않음)
# v3.8.1 목표 우선순위: 본화면 HP 바는 아군 위에도 떠서, diag8에서 아군 중심
# (0.50,0.42) HP 바를 목표로 골라 제자리에 스킬을 썼습니다. 미니맵 목표를
# 우선하고, HP 바는 미니맵 목표와 가까울 때만 위치 보정에 씁니다.
BATTLE_ALLY_EXCLUDE_RATIO = (0.09, 0.07)  # v3.8.3 diag10 적 HP바 (0.438,0.348)까지 제외되던 문제로 축소  # 아군 중심(PLAYER_CENTER_RATIO) 제외 반경 (창 비율 x, y)
BATTLE_HP_NEAR_MINIMAP_DIST = 0.24        # HP 바 목표를 미니맵 목표 보정에 쓸 최대 거리 (창 비율)
BATTLE_EDGE_MARGIN = (0.18, 0.16, 0.82, 0.74)  # 목표가 이 범위 밖(가장자리)이면 방향키로 화면 이동 후 재판정
# v4.0.0 가장자리 HP바 (영상 프레임 053~083 실측): 카메라 과이동 뒤 몬스터가
# 우상단 가장자리에 잘리면 HP바가 화면 끝에 걸리고 길이·픽셀이 조각나 기존
# 목표 기준(길이 0.045w, 120px, 두께 3px)에서 탈락해 목표가 0개가 됐고,
# 커서가 중앙에 고정된 채 E·R이 빈 중앙에 나갔습니다. 가장자리(y<0.15,
# x>0.85 등) 조각 바는 버리지 않고 무리로 묶어 목표로 삼고, 그 방향으로
# 카메라를 옮겨 화면 안으로 들인 뒤 커서를 목표 위에 둡니다.
BATTLE_EDGE_TARGET_RATIO = (0.15, 0.15, 0.85, 0.74)  # 이 범위 밖 HP바 무리는 가장자리 목표 (왼쪽, 위, 오른쪽, 아래)
HP_EDGE_TOP_RATIO = 0.015      # 가장자리 목표 검출 시 HP바를 찾을 상단 시작 비율 (기존 0.06은 상단 잘린 바를 놓침)
HP_EDGE_FRAGMENT_MIN_LEN = 12  # 가장자리 조각 바 최소 길이(px, 창 너비 1024 기준)
HP_EDGE_FRAGMENT_MIN_PX = 24   # 가장자리 조각 바 최소 픽셀(빨강+흰+초록, 면적 스케일)
HP_EDGE_CLUSTER_MIN_PX = 90    # 조각만으로 된 가장자리 무리의 최소 총 픽셀 (면적 스케일)
HP_EDGE_CLUSTER_MIN_RED_PX = 36  # 조각 무리 최소 빨강+초록 픽셀 (흰 글씨/UI 조각 오탐 방지, 면적 스케일)
BATTLE_EDGE_PAN_TRIES = 12     # 가장자리 목표를 화면 안으로 들이는 연속 카메라 이동 상한 (넘으면 가장자리 목표 위에 커서를 두고 시전)
BATTLE_NO_TARGET_RECHECK_SEC = 0.25  # 목표를 못 찾으면 중앙에 시전하지 않고 이 간격으로 카메라 재판정/이동 후 재탐색
CLICK_MIN_INTERVAL = 0.6       # v3.8.1 필드 우클릭 최소 간격(초). 전투 진입 전 과도한 클릭 방지
# ---- v3.7.5 텔레그램 핸드폰 알림 ----
# 운영자 팝업·장시간 멈춤·오류 반복 때 텔레그램으로 알립니다. 설정 서랍에서
# 봇 토큰과 채팅 ID를 넣으면 됩니다 (만드는 순서는 설치안내.txt 참고).
# 비어 있으면 아무것도 보내지 않습니다. 토큰은 진단 zip에서 가려집니다.
TELEGRAM_BOT_TOKEN = ""
TELEGRAM_CHAT_ID = ""
TELEGRAM_COOLDOWN_SEC = 300    # 같은 종류 알림을 다시 보내기까지 최소 간격(초)
ALERT_RENOTIFY_SEC = 60        # 검증 팝업이 해결될 때까지 재알림 간격(초). 첫 알림은 즉시

# 운영자 확인 팝업("운영자 출두야~ ..."): 감지되면 모든 동작을 멈추고 소리로 알림 -> 직접 해결
ALERT_DIR = "alerts"           # 팝업 이미지(템플릿) 폴더
ALERT_THRESHOLD = 0.80         # 팝업으로 판단하는 유사도 기준
ALERT_W, ALERT_H = 340, 70     # F4 로 저장할 팝업 이미지 크기 (마우스 중심)
BLOB_MIN_FILL = 0.25           # 덩어리가 사각형을 채우는 최소 비율
PLAYER_CENTER_RATIO = (0.50, 0.42)  # v3.7.7 내 캐릭터 위치(창 비율). 몬스터 거리순 정렬 기준
PLAYER_EXCLUDE_R = 35          # 화면 중앙(내 캐릭터) 주변 이 반경은 무시
EXCLUDE_RECTS = [(0.75, 0.30, 1.00, 0.50)]  # 무시할 영역(창 비율): 퀘스트창 등

# 마우스를 올렸을 때 뜨는 주황색 이름표로 몬스터 확인 (이름표가 안 뜨면 클릭하지 않음)
HOVER_VERIFY = True
ORANGE_BOX = (-10, -70, 150, 5)  # 커서 기준 이름표 탐색 범위 (왼쪽, 위, 오른쪽, 아래 px)
ORANGE_MIN = 15                  # 새로 생긴 주황 픽셀이 이 수 이상이면 이름표로 판단
# --------------------------------------

# ---- config.json (v2) ----
# 스크립트와 같은 폴더의 config.json을 시작할 때 읽고, 아래 기본값 위에 덮어씁니다.
# 없는 키는 기본값을 쓰고, 파일이 없거나 깨졌으면 기본값으로 동작합니다.
# GUI 슬라이더/체크박스를 바꾸면 save_config()가 이 파일을 다시 써서 다음 실행에도 유지됩니다.
# PyInstaller onefile exe에서는 __file__이 임시 폴더를 가리킨다.
# 설정·템플릿·로그는 exe 옆 폴더에 두고, 내장 리소스는 _MEIPASS에서 읽는다.
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
    RESOURCE_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    RESOURCE_DIR = BASE_DIR
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")


def _seed_bundled_files():
    """exe만 따로 옮겨도 되게, 내장 config.json·몬스터 템플릿을 exe 옆에 복사한다.
    이미 있는 파일은 덮어쓰지 않는다 (F7로 직접 딴 템플릿·바꾼 설정 보존)."""
    if os.path.abspath(RESOURCE_DIR) == os.path.abspath(BASE_DIR):
        return
    import shutil
    try:
        src = os.path.join(RESOURCE_DIR, "config.json")
        if os.path.exists(src) and not os.path.exists(CONFIG_PATH):
            shutil.copy2(src, CONFIG_PATH)
        for name in os.listdir(RESOURCE_DIR):
            if name.lower().endswith((".ico", ".png")):
                dst = os.path.join(BASE_DIR, name)
                if not os.path.exists(dst):
                    shutil.copy2(os.path.join(RESOURCE_DIR, name), dst)
        src_dir = os.path.join(RESOURCE_DIR, "monsters")
        if os.path.isdir(src_dir):
            dst_dir = os.path.join(BASE_DIR, "monsters")
            os.makedirs(dst_dir, exist_ok=True)
            for name in os.listdir(src_dir):
                dst = os.path.join(dst_dir, name)
                if name.lower().endswith(".png") and not os.path.exists(dst):
                    shutil.copy2(os.path.join(src_dir, name), dst)
    except Exception as e:
        print(f"내장 파일 복사 실패: {e}")


_seed_bundled_files()
_CONFIG_KEYS = [
    "AUTO_UPDATE", "AUTO_START", "WINDOW_TITLE", "TEMPLATE_DIR", "TARGET_NAME", "THRESHOLD", "ROI_RATIO",
    "WINDOW_PROFILES", "STUCK_ALERT_MIN", "BANJASA_BATTLE_MAX_SEC",
    "SCAN_INTERVAL", "SAME_SPOT_COOLDOWN", "SAME_SPOT_RADIUS", "CLICK_JITTER",
    "TEMPLATE_W", "TEMPLATE_H", "TEMPLATE_SCALES", "GAUGE_ROI_RATIO", "GAUGE_GREEN_MIN", "GAUGE_LOW_THRESHOLD_PX", "GAUGE_KEYS",
    "GAUGE_KEY_METHOD",
    "GAUGE_PRESS_COUNT", "GAUGE_PRESS_HOLD", "GAUGE_PRESS_GAP", "GAUGE_MIN_INTERVAL",
    "GAUGE_FIRE_WITHOUT_ARM", "GAUGE_MAX_RETRY", "GAUGE_RETRY_COOLDOWN",
    "GAUGE_ACTIVATE_RETRIES", "GAUGE_ACTIVATE_WAIT",
    "GAUGE_VERIFY_AFTER_PRESS", "GAUGE_VERIFY_WAIT",
    "GAUGE_HSV_LOW", "GAUGE_HSV_HIGH", "GAUGE_EMPTY_CONFIRM", "GAUGE_EMPTY_CONFIRM_SEC",
    "GAUGE_AFTER_BATTLE_CONFIRM", "GAUGE_AFTER_BATTLE_CONFIRM_SEC",
    "FIELD_CLICK_WAIT_SEC", "FIELD_PENDING_MAX_SEC", "FIELD_MOTION_THRESHOLD", "MODE", "COLOR_ROI_RATIO",
    "COLOR_V_MIN", "COLOR_S_MAX", "BLOB_W", "BLOB_H", "BLOB_MAX_RATIO",
    "MAX_TRIES_PER_SCAN", "FAIL_COOLDOWN", "FAIL_RADIUS", "MOVE_STEPS",
    "PRE_HOVER_DELAY", "VERIFY_DELAY", "CLICK_HOLD", "FIRE_SKIP", "FIRE_MARGIN",
    "FIRE_MIN", "FIRE_LOW", "FIRE_HIGH", "ITEM_DIR", "ITEM_ROI_RATIO", "ITEM_THRESHOLD",
    "ITEM_HIGH_SCORE", "ITEM_DEBUG_LOW", "ITEM_W",
    "ITEM_H", "ITEM_PER_DROP", "BATTLE_ROI_RATIO", "BATTLE_BLACK_V",
    "BATTLE_BLACK_RATIO", "BATTLE_BLACK_EXIT_RATIO", "BATTLE_EXIT_CONFIRM_SEC",
    "BATTLE_EXIT_GAUGE_CONFIRM_SEC", "BATTLE_ENTRY_CONFIRM_FRAMES", "BATTLE_ENTRY_PENDING_BLACK_RATIO", "BATTLE_EXIT_CONFIRM_FRAMES", "BATTLE_EVIDENCE_LOG_SEC", "BATTLE_RESUME_DELAY", "BATTLE_ENTRY_KEYS", "BATTLE_ENTRY_DELAY", "BATTLE_KEY_HOLD", "BATTLE_KEY_METHOD",
    "BATTLE_MODE", "BATTLE_JUDGE_DELAY", "BATTLE_PAN_WAIT", "BATTLE_PAN_ARROW_HOLD",
    "BATTLE_CENTER_TOLERANCE", "BATTLE_PAN_SPEED", "BATTLE_PAN_SPEED_MEASURED", "VIEWPORT_PAN_SPEED", "VIEWPORT_ALIGN_TOLERANCE", "BATTLE_PAN_GAIN",
    "BATTLE_PAN_MAX_HOLD", "BATTLE_PAN_MIN_HOLD", "BATTLE_CENTER_PAN_TRIES",
    "BATTLE_PAN_STREAK_MAX", "VIEWPORT_ALIGN_GAIN",
    "VIEWPORT_ALIGN_MAX_HOLD", "VIEWPORT_ALIGN_MIN_HOLD", "VIEWPORT_ALIGN_TRIES",
    "VIEWPORT_ALIGN_WAIT", "BATTLE_CENTER_PAN_WAIT", "VIEWPORT_ALIGN_BUDGET_SEC", "MINIMAP_ROI_RATIO", "MINIMAP_ENEMY_COLORS", "MINIMAP_ALLY_COLORS",
    "MINIMAP_COLOR_TOL", "MINIMAP_CLUSTER_GAP", "MINIMAP_MIN_CLUSTER_PX",
    "MINIMAP_MAX_CLUSTER_W", "MINIMAP_MAX_CLUSTER_H", "MINIMAP_LINE_MIN", "MINIMAP_MAX_CLUSTER_PX", "MINIMAP_MIN_CLUSTER_FILL", "MINIMAP_MAX_CLUSTER_ASPECT", "BATTLE_CURSOR_RATIO",
    "BATTLE_SEQ_SMALL", "BATTLE_SEQ_LARGE", "BATTLE_UNIT_KEY", "BATTLE_REPEAT_KEYS",
    "BATTLE_REPEAT_INTERVAL", "BATTLE_OPEN_KEY_GAP", "BATTLE_Q_DEBUFF_DELAY", "BATTLE_MAX_TIME",
    "BATTLE_VIEW_RATIO", "TARGET_OFFSET_RATIO", "TARGET_SCALE", "TARGET_TRACK_INTERVAL",
    "TARGET_CURSOR_CLAMP", "HP_RED_MIN_R", "HP_RED_DOMINANCE", "HP_WHITE_MIN",
    "HP_WHITE_MAX_SPREAD", "HP_BAR_MIN_LEN", "HP_BAR_MAX_LEN", "HP_BAR_MAX_THICK",
    "HP_SEARCH_RADIUS_RATIO", "HP_ALIVE_MIN_PX", "HP_DEAD_CONFIRM", "HP_NO_BAR_CONFIRM",
    "BATTLE_SCREEN_TARGET", "BATTLE_JUDGE_RETRIES", "BATTLE_FAST_RETREAT",
    "BATTLE_RETREAT_KEY", "BATTLE_RETREAT_COUNT", "BATTLE_RETREAT_GAP",
    "BATTLE_EARLY_RETREAT", "BATTLE_EARLY_RETREAT_MAX_LEFT",
    "BATTLE_EARLY_RETREAT_WAIT_SEC", "BATTLE_EARLY_RETREAT_MIN_START_BARS",
    "BATTLE_EARLY_RETREAT_MIN_START_UNITS", "BATTLE_EARLY_RETREAT_MAX_WHITE_RATIO",
    "BATTLE_MANA_RETREAT", "BATTLE_MANA_MIN_RATIO", "BATTLE_MANA_CONFIRM",
    "HP_TARGET_MIN_LEN_RATIO",
    "HP_TARGET_MIN_PX", "HP_TARGET_CURSOR_DY", "BATTLE_ALLY_EXCLUDE_RATIO",
    "BATTLE_HP_NEAR_MINIMAP_DIST", "BATTLE_EDGE_MARGIN", "BATTLE_EDGE_TARGET_RATIO",
    "HP_EDGE_TOP_RATIO", "HP_EDGE_FRAGMENT_MIN_LEN", "HP_EDGE_FRAGMENT_MIN_PX",
    "HP_EDGE_CLUSTER_MIN_PX", "HP_EDGE_CLUSTER_MIN_RED_PX", "HP_TARGET_CONFIRM_FRAMES", "HP_UI_EXCLUDE_RATIO",
    "BATTLE_EDGE_PAN_TRIES", "BATTLE_NO_TARGET_RECHECK_SEC", "CLICK_MIN_INTERVAL",
    "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_COOLDOWN_SEC",
    "ALERT_RENOTIFY_SEC",
    "ALERT_DIR", "ALERT_THRESHOLD",
    "ALERT_W", "ALERT_H", "BLOB_MIN_FILL", "PLAYER_CENTER_RATIO", "PLAYER_EXCLUDE_R", "EXCLUDE_RECTS",
    "HOVER_VERIFY", "ORANGE_BOX", "ORANGE_MIN",
]
# 픽셀 좌표/HSV처럼 정수여야 하는 튜플 (float로 읽으면 이미지 슬라이스에서 TypeError)
_CONFIG_INT_TUPLES = {"ORANGE_BOX", "BLOB_W", "BLOB_H",
                      "GAUGE_HSV_LOW", "GAUGE_HSV_HIGH", "FIRE_LOW", "FIRE_HIGH"}
_CONFIG_TUPLES = {
    "ROI_RATIO", "GAUGE_ROI_RATIO", "GAUGE_HSV_LOW", "GAUGE_HSV_HIGH",
    "COLOR_ROI_RATIO", "BLOB_W", "BLOB_H",
    "PRE_HOVER_DELAY", "CLICK_HOLD", "FIRE_LOW", "FIRE_HIGH", "BATTLE_ROI_RATIO",
    "ITEM_ROI_RATIO", "ORANGE_BOX", "MINIMAP_ROI_RATIO", "BATTLE_CURSOR_RATIO",
    "BATTLE_VIEW_RATIO", "TARGET_OFFSET_RATIO", "TARGET_SCALE", "TARGET_CURSOR_CLAMP",
    "BATTLE_CENTER_TOLERANCE", "BATTLE_PAN_SPEED", "BATTLE_PAN_SPEED_MEASURED", "VIEWPORT_PAN_SPEED", "VIEWPORT_ALIGN_TOLERANCE",
    "HP_SEARCH_RADIUS_RATIO", "PLAYER_CENTER_RATIO", "BATTLE_ALLY_EXCLUDE_RATIO",
    "BATTLE_EDGE_MARGIN", "BATTLE_EDGE_TARGET_RATIO", "HP_UI_EXCLUDE_RATIO",
}
# 키 이름 튜플로 읽어야 하는 설정 (config.json에는 문자열 목록으로 저장됨)
_CONFIG_KEY_TUPLES = {"GAUGE_KEYS", "BATTLE_ENTRY_KEYS", "BATTLE_SEQ_SMALL",
                      "BATTLE_SEQ_LARGE", "BATTLE_REPEAT_KEYS"}


def _config_defaults():
    return {k: globals()[k] for k in _CONFIG_KEYS}


def profile_name_for(idx):
    """창 번호(0부터)의 프로필 이름. 범위 밖/잘못된 값이면 기본값."""
    try:
        name = WINDOW_PROFILES[int(idx)]
    except Exception:
        name = "거북궁사" if int(idx or 0) == 0 else "석사자"
    return name if name in PROFILE_DEFS else "석사자"


def apply_profile(idx=None, name=None):
    """프로필 값을 전역(TARGET_NAME/MODE/BATTLE_MODE)에 적용하고 이름을 반환.
    엔진 단일 스레드가 창을 순서대로 처리하므로 창 처리 직전에 부르면 된다."""
    pname = name if name in PROFILE_DEFS else profile_name_for(idx or 0)
    for key, value in PROFILE_DEFS[pname].items():
        globals()[key] = value
    return pname


def apply_profile_for_window(win):
    """마우스가 올라간 창 등 특정 창의 프로필을 적용 (F6/F7 진단·저장용)."""
    try:
        wins = find_windows()
        for i, w in enumerate(wins):
            if getattr(w, "_hWnd", None) is not None and getattr(w, "_hWnd", None) == getattr(win, "_hWnd", None):
                return apply_profile(i)
    except Exception:
        pass
    return apply_profile(0)


def _apply_config_value(key, value):
    """config 값 하나를 타입 변환해 전역에 적용. 잘못된 값이면 예외."""
    if key in _CONFIG_INT_TUPLES and isinstance(value, (list, tuple)):
        value = tuple(int(round(float(v))) for v in value)
    elif key in _CONFIG_TUPLES and isinstance(value, (list, tuple)):
        value = tuple(float(v) for v in value)
    elif key in _CONFIG_KEY_TUPLES and isinstance(value, (list, tuple)):
        value = tuple(str(v) for v in value)
    elif key in ("MINIMAP_ENEMY_COLORS", "MINIMAP_ALLY_COLORS") and isinstance(value, list):
        value = [tuple(int(c) for c in color) for color in value
                 if isinstance(color, (list, tuple)) and len(color) == 3]
    elif key == "EXCLUDE_RECTS" and isinstance(value, list):
        value = [tuple(float(v) for v in r) for r in value]
    elif isinstance(globals().get(key), bool):
        value = bool(value)
    elif isinstance(globals().get(key), int):
        value = int(value)
    elif isinstance(globals().get(key), float):
        value = float(value)
    globals()[key] = value


def load_config(path=None):
    """config.json을 읽어 전역 설정에 적용합니다. 실패하면 기본값을 그대로 씁니다."""
    path = path or CONFIG_PATH
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return False
    except Exception as e:
        print(f"config.json을 읽지 못했습니다 ({e}). 기본값으로 동작합니다.")
        return False
    if not isinstance(data, dict):
        return False
    for key, value in data.items():
        if key not in _CONFIG_KEYS:
            continue
        try:
            _apply_config_value(key, value)
        except Exception as e:
            print(f"config 값 무시 ({key}={value!r}): {e}")
    # v3.5 프로필 검증/마이그레이션: 없는 구버전 config는 기존 TARGET_NAME을
    # 창 #1 프로필로 보고, 나머지 창은 석사자 반자사로 둔다.
    profiles = globals().get("WINDOW_PROFILES")
    if not isinstance(profiles, (list, tuple)) or not profiles:
        first = globals().get("TARGET_NAME") if globals().get("TARGET_NAME") in PROFILE_DEFS else "거북궁사"
        profiles = [first, "석사자", "석사자", "석사자"]
    profiles = [str(x) if str(x) in PROFILE_DEFS else "석사자" for x in profiles]
    while len(profiles) < 4:
        profiles.append("석사자")
    globals()["WINDOW_PROFILES"] = profiles[:8]
    # v3.2 마이그레이션: v3.1 기본값이 config.json에 저장돼 있으면 새 기본값으로 올립니다.
    # (NoriTool.py만 교체해도 HP 바 수정이 적용되게 하기 위함입니다.)
    if globals().get("HP_BAR_MAX_LEN") == 90:
        globals()["HP_BAR_MAX_LEN"] = 175
        print("config 마이그레이션: HP_BAR_MAX_LEN 90 -> 175 (v3.2)")
    if globals().get("HP_WHITE_MIN") == 205:
        globals()["HP_WHITE_MIN"] = 190
        print("config 마이그레이션: HP_WHITE_MIN 205 -> 190 (v3.2)")
    # v3.7.5 마이그레이션: 실전투 화면 실측으로 미니맵 기본값이 바뀌었습니다.
    # 자동 업데이트는 config.json을 보존하므로, 옛 기본값이 그대로 저장돼 있으면
    # 새 기본값으로 올립니다 (사용자가 직접 바꾼 값은 건드리지 않습니다).
    if tuple(globals().get("MINIMAP_ROI_RATIO") or ()) == (0.034, 0.846, 0.210, 0.977):
        globals()["MINIMAP_ROI_RATIO"] = (0.005, 0.830, 0.245, 0.985)
        print("config 마이그레이션: MINIMAP_ROI_RATIO 실측값으로 교체 (v3.7.5)")
    _old_enemy = [(246, 201, 131), (53, 63, 103), (255, 255, 255)]
    if [tuple(c) for c in (globals().get("MINIMAP_ENEMY_COLORS") or [])] == _old_enemy:
        globals()["MINIMAP_ENEMY_COLORS"] = [(199, 171, 84), (246, 201, 131), (255, 255, 255)]
        print("config 마이그레이션: MINIMAP_ENEMY_COLORS 실측 노란색으로 교체 (v3.7.5)")
    _old_ally = [(87, 140, 138), (69, 97, 104)]
    if [tuple(c) for c in (globals().get("MINIMAP_ALLY_COLORS") or [])] == _old_ally:
        globals()["MINIMAP_ALLY_COLORS"] = [(56, 72, 104), (87, 140, 138), (69, 97, 104)]
        print("config 마이그레이션: MINIMAP_ALLY_COLORS 실측 파란색 추가 (v3.7.5)")
    if globals().get("MINIMAP_COLOR_TOL") == 30:
        globals()["MINIMAP_COLOR_TOL"] = 45
        print("config 마이그레이션: MINIMAP_COLOR_TOL 30 -> 45 (v3.7.5)")
    # v3.7.6 마이그레이션: 검정 미니맵 실측 색상. 옛 기본값(v3.7.5 이전)이
    # config에 남아 있으면 교체합니다. 상대 점 (135,116,20)은 기존 기준색과
    # 거리 106이라 허용오차 45로는 0px였습니다 (diag4 실측).
    _enemy_now = [tuple(c) for c in (globals().get("MINIMAP_ENEMY_COLORS") or [])]
    if (135, 116, 20) not in _enemy_now and _enemy_now in (
            _old_enemy, [(199, 171, 84), (246, 201, 131), (255, 255, 255)]):
        globals()["MINIMAP_ENEMY_COLORS"] = [(135, 116, 20), (199, 171, 84),
                                            (246, 201, 131), (255, 255, 255)]
        print("config 마이그레이션: MINIMAP_ENEMY_COLORS 검정 미니맵 색 추가 (v3.7.6)")
    _ally_now = [tuple(c) for c in (globals().get("MINIMAP_ALLY_COLORS") or [])]
    if (80, 116, 112) not in _ally_now and _ally_now in (
            _old_ally, [(56, 72, 104), (87, 140, 138), (69, 97, 104)]):
        globals()["MINIMAP_ALLY_COLORS"] = [(80, 116, 112), (68, 96, 104),
                                           (56, 72, 104), (87, 140, 138), (69, 97, 104)]
        print("config 마이그레이션: MINIMAP_ALLY_COLORS 검정 미니맵 색 추가 (v3.7.6)")
    if globals().get("BATTLE_OPEN_KEY_GAP") == 0.4:
        globals()["BATTLE_OPEN_KEY_GAP"] = 0.3
        print("config 마이그레이션: BATTLE_OPEN_KEY_GAP 0.4 -> 0.3 (v3.7.6)")
    if globals().get("MINIMAP_CLUSTER_GAP") == 7:
        globals()["MINIMAP_CLUSTER_GAP"] = 10
        print("config 마이그레이션: MINIMAP_CLUSTER_GAP 7 -> 10 (v3.7.6)")
    if globals().get("BATTLE_JUDGE_RETRIES") == 3:
        globals()["BATTLE_JUDGE_RETRIES"] = 2
        print("config 마이그레이션: BATTLE_JUDGE_RETRIES 3 -> 2 (v3.7.6)")
    # v3.7.7 마이그레이션: diag5 실측 게이지 ROI/HSV. 옛 기본값이면 교체.
    if tuple(globals().get("GAUGE_ROI_RATIO") or ()) == (0.07, 0.870, 0.20, 0.892):
        globals()["GAUGE_ROI_RATIO"] = (0.06, 0.855, 0.22, 0.905)
        print("config 마이그레이션: GAUGE_ROI_RATIO 실측 확대 (v3.7.7)")
    if tuple(globals().get("GAUGE_HSV_LOW") or ()) == (40, 80, 80):
        globals()["GAUGE_HSV_LOW"] = (35, 60, 60)
        print("config 마이그레이션: GAUGE_HSV_LOW 하한 완화 (v3.7.7)")
    if tuple(globals().get("GAUGE_HSV_HIGH") or ()) == (85, 255, 255):
        globals()["GAUGE_HSV_HIGH"] = (90, 255, 255)
        print("config 마이그레이션: GAUGE_HSV_HIGH 상한 확대 (v3.7.7)")
    # v3.8.0 마이그레이션: 몬스터 색적 속도/정확도. 옛 기본값이면 교체.
    if globals().get("THRESHOLD") == 0.70:
        globals()["THRESHOLD"] = 0.60
        print("config 마이그레이션: THRESHOLD 0.70 -> 0.60 (v3.8.0)")
    if globals().get("SCAN_INTERVAL") == 0.15:
        globals()["SCAN_INTERVAL"] = 0.05
    if tuple(globals().get("PRE_HOVER_DELAY") or ()) == (0.04, 0.08):
        globals()["PRE_HOVER_DELAY"] = (0.02, 0.04)
    if globals().get("VERIFY_DELAY") == 0.07:
        globals()["VERIFY_DELAY"] = 0.03
    if globals().get("ORANGE_MIN") == 25:
        globals()["ORANGE_MIN"] = 15
    if globals().get("FAIL_COOLDOWN") == 3.0:
        globals()["FAIL_COOLDOWN"] = 1.5
    if globals().get("MAX_TRIES_PER_SCAN") == 3:
        globals()["MAX_TRIES_PER_SCAN"] = 4
    if globals().get("MOVE_STEPS") == 5:
        globals()["MOVE_STEPS"] = 3
    if globals().get("SAME_SPOT_COOLDOWN") == 1.2:
        globals()["SAME_SPOT_COOLDOWN"] = 0.8
    # v3.8.3 마이그레이션: 부대별 점 색 추가 + 아군 제외 반경 축소.
    _enemy_now = [tuple(c) for c in (globals().get("MINIMAP_ENEMY_COLORS") or [])]
    for _c in [(211, 155, 124), (247, 199, 128), (124, 68, 52),
               (100, 52, 40), (151, 56, 36), (243, 223, 179)]:
        if _c not in _enemy_now:
            _enemy_now.append(_c)
    globals()["MINIMAP_ENEMY_COLORS"] = _enemy_now
    _ally_now = [tuple(c) for c in (globals().get("MINIMAP_ALLY_COLORS") or [])]
    for _c in [(112, 155, 155), (72, 112, 112)]:
        if _c not in _ally_now:
            _ally_now.append(_c)
    globals()["MINIMAP_ALLY_COLORS"] = _ally_now
    if tuple(globals().get("BATTLE_ALLY_EXCLUDE_RATIO") or ()) == (0.12, 0.10):
        globals()["BATTLE_ALLY_EXCLUDE_RATIO"] = (0.09, 0.07)
        print("config 마이그레이션: BATTLE_ALLY_EXCLUDE_RATIO 축소 (v3.8.3)")
    # v3.8.9 마이그레이션: 사용자 본인 키기록 실측 반영. 옛 기본값이면 교체.
    # 실측: 오프닝 F1->1->Q->E (간격 0.114~0.125초), 반복 E->R (중앙값
    # 0.117초), 방향키 없음(커서를 몬스터 무리에 고정), ESC x2 간격 0.122초.
    if tuple(globals().get("BATTLE_REPEAT_KEYS") or ()) == ("r", "e"):
        globals()["BATTLE_REPEAT_KEYS"] = ("e", "r")
        print("config 마이그레이션: BATTLE_REPEAT_KEYS E->R 순서 (v3.8.9 실측)")
    if tuple(globals().get("BATTLE_SEQ_SMALL") or ()) == ("f1", "q", "e"):
        globals()["BATTLE_SEQ_SMALL"] = ("f1", "1", "q", "e")
        print("config 마이그레이션: 오프닝 F1->1->Q->E (v3.8.9 실측)")
    if tuple(globals().get("BATTLE_SEQ_LARGE") or ()) == ("e", "f1", "q"):
        globals()["BATTLE_SEQ_LARGE"] = ("e", "f1", "1", "q")
    if globals().get("BATTLE_REPEAT_INTERVAL") == 0.5:
        globals()["BATTLE_REPEAT_INTERVAL"] = 0.12
        print("config 마이그레이션: 반복 간격 0.5 -> 0.12초 (v3.8.9 실측)")
    if globals().get("BATTLE_OPEN_KEY_GAP") == 0.3:
        globals()["BATTLE_OPEN_KEY_GAP"] = 0.12
    if globals().get("BATTLE_KEY_HOLD") == 0.12:
        globals()["BATTLE_KEY_HOLD"] = 0.05
    if globals().get("BATTLE_PAN_ARROW_HOLD") == 0.45:
        globals()["BATTLE_PAN_ARROW_HOLD"] = 0.18
        print("config 마이그레이션: BATTLE_PAN_ARROW_HOLD 0.45 -> 0.18 (v3.8.5)")
    # v3.9.0 마이그레이션: 뷰포트 폐루프 정렬은 재측정이 빨라야 1초 안에 끝남.
    if globals().get("BATTLE_PAN_WAIT") == 0.4:
        globals()["BATTLE_PAN_WAIT"] = 0.05
        print("config 마이그레이션: BATTLE_PAN_WAIT 0.4 -> 0.05 (v3.9.0 빠른 정렬)")
    if globals().get("BATTLE_JUDGE_DELAY") == 0.15:
        globals()["BATTLE_JUDGE_DELAY"] = 0.05
        print("config 마이그레이션: BATTLE_JUDGE_DELAY 0.15 -> 0.05 (v3.9.0 0.25초 정렬)")
    if globals().get("VIEWPORT_ALIGN_WAIT") == 0.05:
        globals()["VIEWPORT_ALIGN_WAIT"] = 0.14
        print("config 마이그레이션: VIEWPORT_ALIGN_WAIT 0.05 -> 0.14 (v3.9.3 진동 방지)")
    # v3.9.7 마이그레이션: 실측 속도 기준 방향키 1회 이동 상한 조정.
    if globals().get("VIEWPORT_ALIGN_MAX_HOLD") == 0.20:
        globals()["VIEWPORT_ALIGN_MAX_HOLD"] = 0.35
        print("config 마이그레이션: VIEWPORT_ALIGN_MAX_HOLD 0.20 -> 0.35 (v3.9.7)")
    if globals().get("BATTLE_PAN_MAX_HOLD") == 0.85:
        globals()["BATTLE_PAN_MAX_HOLD"] = 0.75
        print("config 마이그레이션: BATTLE_PAN_MAX_HOLD 0.85 -> 0.75 (v3.9.7)")
    if globals().get("FIELD_CLICK_WAIT_SEC") == 3.5:
        globals()["FIELD_CLICK_WAIT_SEC"] = 2.2
        print("config 마이그레이션: FIELD_CLICK_WAIT_SEC 3.5 -> 2.2 (v3.8.5)")
    # v3.9.9 마이그레이션: diag16 실측 카메라 속도. 옛 속도는 실제의 절반
    # 이하라 이동 시간이 길어져 오차가 반대쪽으로 크게 튀었습니다.
    if tuple(globals().get("BATTLE_PAN_SPEED") or ()) == (0.72, 0.60):
        globals()["BATTLE_PAN_SPEED"] = (1.10, 1.20)
        print("config 마이그레이션: BATTLE_PAN_SPEED 실측값으로 교체 (v3.9.9)")
    # v4.0.0 교차검증 마이그레이션: 이동 계획 속도는 보수적으로(1.50,1.30),
    # 뷰포트 정렬 1회 상한 0.20초 복구, R·E 커서는 HP바 중심(DY 0).
    # 실측 속도(뷰포트 2.55,1.50 / 본화면 1.10,1.20)는 예측용으로 유지합니다.
    if tuple(globals().get("BATTLE_PAN_SPEED") or ()) == (1.10, 1.20):
        globals()["BATTLE_PAN_SPEED"] = (1.50, 1.30)
        print("config 마이그레이션: BATTLE_PAN_SPEED (1.10,1.20) -> (1.50,1.30) 계획용 (v4.0.0)")
    if globals().get("VIEWPORT_ALIGN_MAX_HOLD") == 0.35:
        globals()["VIEWPORT_ALIGN_MAX_HOLD"] = 0.20
        print("config 마이그레이션: VIEWPORT_ALIGN_MAX_HOLD 0.35 -> 0.20 (v4.0.0)")
    if globals().get("HP_TARGET_CURSOR_DY") == 0.055:
        globals()["HP_TARGET_CURSOR_DY"] = 0.0
        print("config 마이그레이션: HP_TARGET_CURSOR_DY 0.055 -> 0 (HP바 중심, v4.0.0)")
    # v4.0.1 마이그레이션: 오프닝 지연 단축. 전투 확정 뒤 추가 판정 대기는 제거.
    if globals().get("BATTLE_JUDGE_DELAY") in (0.05, 0.15):
        globals()["BATTLE_JUDGE_DELAY"] = 0.0
        print("config 마이그레이션: BATTLE_JUDGE_DELAY -> 0 (즉시 판정, v4.0.1)")
    return True


def save_config(path=None):
    """현재 전역 설정을 config.json에 저장합니다. (GUI 슬라이더 변경 시 호출)"""
    path = path or CONFIG_PATH
    data = {}
    for key in _CONFIG_KEYS:
        value = globals()[key]
        if key in ("TARGET_NAME", "MODE", "BATTLE_MODE"):
            # 전역값은 마지막으로 처리한 창 프로필일 수 있어 창 #1 기준으로 기록
            value = PROFILE_DEFS[profile_name_for(0)][key]
        if isinstance(value, tuple):
            value = list(value)
        elif key == "EXCLUDE_RECTS":
            value = [list(r) for r in value]
        data[key] = value
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"config.json을 저장하지 못했습니다: {e}")
        return False


TELEGRAM_SETTINGS_PATH = os.path.join(BASE_DIR, "telegram_settings.json")


def apply_telegram_settings_file(path=None, save=True):
    """옆 폴더 telegram_settings.json이 있으면 텔레그램 설정을 자동 반영합니다. (v3.8.1)

    토큰을 공개 드라이브 zip/업데이트 패키지에 넣지 않기 위한 방식입니다.
    사용자가 프로그램 옆 폴더에 아래 형식 파일을 두면 시작할 때 읽어
    config.json에 저장합니다. 파일이 없거나 깨졌으면 아무것도 하지 않습니다.
      {"bot_token": "123456:ABC...", "chat_id": "123456789"}
    키 이름은 TELEGRAM_BOT_TOKEN/token, TELEGRAM_CHAT_ID/chat_id 모두 됩니다.
    토큰 값은 로그에 찍지 않습니다."""
    path = path or TELEGRAM_SETTINGS_PATH
    try:
        if not os.path.exists(path):
            return False
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return False
        token = str(data.get("TELEGRAM_BOT_TOKEN") or data.get("bot_token")
                    or data.get("token") or "").strip()
        chat_id = str(data.get("TELEGRAM_CHAT_ID") or data.get("chat_id")
                      or "").strip()
        if not token and not chat_id:
            return False
        if token:
            globals()["TELEGRAM_BOT_TOKEN"] = token
        if chat_id:
            globals()["TELEGRAM_CHAT_ID"] = chat_id
        if save:
            save_config()
        print("telegram_settings.json에서 텔레그램 알림 설정을 반영했습니다. "
              "설정 서랍의 테스트 알림으로 확인하세요.")
        return True
    except Exception as e:
        print(f"telegram_settings.json을 읽지 못했습니다 ({e}). 기존 설정을 씁니다.")
        return False


# ---- 파일 로그 (v2) ----
# noritool.log에 시간·창 태그와 함께 남깁니다. 2MB가 넘으면 교체하고 3개까지 보관합니다.
# print()는 그대로 두어 GUI 로그 서랍도 계속 동작합니다.
_logger = logging.getLogger("gersang")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_logger():
    if _logger.handlers:
        return
    try:
        handler = logging.handlers.RotatingFileHandler(
            os.path.join(BASE_DIR, "noritool.log"), maxBytes=2 * 1024 * 1024,
            backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s",
                                               "%Y-%m-%d %H:%M:%S"))
        _logger.addHandler(handler)
    except Exception:
        pass


_setup_logger()


_telegram_last_sent = {}


def send_telegram(text, key="alert", force=False):
    """텔레그램으로 알림을 보냅니다. (v3.7.5)

    토큰/채팅 ID가 비어 있으면 아무것도 하지 않고 False를 반환합니다.
    같은 key 알림은 TELEGRAM_COOLDOWN_SEC 안에 다시 보내지 않습니다
    (force=True면 쿨다운 무시, 테스트 버튼용). 전송 실패해도 예외를
    밖으로 던지지 않습니다. 네트워크 대기가 사냥을 막지 않게 호출자는
    notify_telegram(스레드)을 쓰는 것이 좋습니다."""
    token = str(globals().get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = str(globals().get("TELEGRAM_CHAT_ID") or "").strip()
    if not token or not chat_id:
        return False
    now = time.time()
    if not force and now - _telegram_last_sent.get(key, 0.0) < float(TELEGRAM_COOLDOWN_SEC):
        return False
    try:
        import urllib.parse
        import urllib.request
        data = urllib.parse.urlencode(
            {"chat_id": chat_id, "text": str(text)[:1000]}).encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage", data=data)
        with urllib.request.urlopen(req, timeout=8) as resp:
            ok = 200 <= int(getattr(resp, "status", 200)) < 300
        if ok:
            _telegram_last_sent[key] = now
        return ok
    except Exception as e:
        try:
            print(f"텔레그램 알림 전송 실패: {e}")
        except Exception:
            pass
        return False


def notify_telegram(text, key="alert", force=False):
    """알림을 별도 스레드로 보냅니다. 설정이 없으면 즉시 반환합니다.
    force=True면 쿨다운 없이 즉시 보냅니다 (검증 팝업 첫 알림용)."""
    if not str(globals().get("TELEGRAM_BOT_TOKEN") or "").strip():
        return False
    if not str(globals().get("TELEGRAM_CHAT_ID") or "").strip():
        return False
    threading.Thread(target=send_telegram, args=(text, key),
                     kwargs={"force": force}, daemon=True).start()
    return True


def prepare_workspace():
    """처음 실행에 필요한 폴더를 자동 준비합니다. (v3.7 원클릭)"""
    for name in (TEMPLATE_DIR, ALERT_DIR, ITEM_DIR):
        try:
            os.makedirs(os.path.join(BASE_DIR, name), exist_ok=True)
        except Exception as e:
            print(f"폴더 준비 실패 ({name}): {e}")



# ---- 수동 사냥 키 기록 (v3.8.8) ----
# 사용자가 직접 사냥하는 동안 누르는 키/클릭과 시각, 마우스 위치만 기록합니다.
# GetAsyncKeyState 수동 감시만 쓰므로 게임 입력에 간섭하지 않습니다.
_KEY_RECORD_KEYS = {
    0x70: "F1", 0x51: "Q", 0x45: "E", 0x52: "R", 0x31: "1", 0x32: "2",
    0x25: "LEFT", 0x26: "UP", 0x27: "RIGHT", 0x28: "DOWN",
    0x1B: "ESC", 0x12: "ALT", 0x48: "H", 0x57: "W", 0x20: "SPACE",
    0x01: "MOUSE_LEFT", 0x02: "MOUSE_RIGHT",
}
_key_record_stop = None
_key_record_thread = None


def _cursor_pos():
    try:
        class _PT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        pt = _PT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y
    except Exception:
        return -1, -1


def key_record_running():
    return _key_record_thread is not None and _key_record_thread.is_alive()


def start_key_record():
    """키 기록 시작. 이미 기록 중이면 False."""
    global _key_record_stop, _key_record_thread
    if key_record_running():
        return False
    import datetime
    path = os.path.join(BASE_DIR, "key_record.log")
    stop = threading.Event()
    _key_record_stop = stop

    def _run():
        start = time.time()
        prev = {vk: False for vk in _KEY_RECORD_KEYS}
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"# 키 기록 시작 {datetime.datetime.now():%Y-%m-%d %H:%M:%S.%f}"[:-3]
                        + f" 버전 {VERSION}\n")
                f.write("# 경과ms,절대시각,키,상태(down/up),마우스x,마우스y\n")
                f.flush()
                while not stop.is_set():
                    now = time.time()
                    for vk, name in _KEY_RECORD_KEYS.items():
                        try:
                            down = bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
                        except Exception:
                            down = False
                        if down != prev[vk]:
                            prev[vk] = down
                            x, y = _cursor_pos()
                            stamp = datetime.datetime.fromtimestamp(now)
                            f.write(f"{int((now-start)*1000)},"
                                    f"{stamp:%H:%M:%S}.{stamp.microsecond//1000:03d},"
                                    f"{name},{'down' if down else 'up'},{x},{y}\n")
                            f.flush()
                    time.sleep(0.005)
                f.write(f"# 키 기록 중지 {datetime.datetime.now():%Y-%m-%d %H:%M:%S.%f}"[:-3]
                        + f" 총 {int((time.time()-start)*1000)}ms\n")
        except Exception as e:
            print(f"키 기록 오류: {e}")

    _key_record_thread = threading.Thread(target=_run, daemon=True, name="key-record")
    _key_record_thread.start()
    log_event("", "키 기록 시작 (수동 사냥 키/클릭/마우스 위치를 key_record.log에 기록)")
    return True


def stop_key_record():
    global _key_record_stop
    if not key_record_running():
        return False
    _key_record_stop.set()
    _key_record_thread.join(timeout=2)
    log_event("", "키 기록 중지")
    return True


# ---- 진단 파일 묶기 (v3.7.1) ----
# 원격 감시 대신, 로그·설정·판정 이미지·현재 화면을 zip 하나로 묶어
# 사용자가 그대로 보내면 원인을 확인할 수 있게 합니다.
_DIAG_FILES = ("noritool.log", "noritool.log.1", "noritool.log.2", "noritool.log.3",
               "noritool_error.log",
               "battle_debug.png", "minimap_debug.png", "gauge_debug.png",
               "gauge_roi.png", "hover_debug.png", "item_debug.png", "debug.png",
               "key_record.log")
_DIAG_SENSITIVE = ("password", "passwd", "token", "secret", "api_key", "apikey",
                   "credential", "auth", "chat_id")


def _diag_sanitized_config(path):
    """config.json을 읽어 민감해 보이는 값만 가린 JSON 문자열 반환. 실패하면 None."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return None
    if isinstance(data, dict):
        for key in list(data):
            if any(word in str(key).lower() for word in _DIAG_SENSITIVE):
                data[key] = "***"
    return json.dumps(data, ensure_ascii=False, indent=2)


def make_diagnostic_zip(base_dir=None, out_dir=None, capture=True):
    """진단 zip을 만들어 경로를 반환합니다. 없는 파일이 있어도 죽지 않습니다."""
    import datetime
    import platform
    import zipfile
    base_dir = base_dir or BASE_DIR
    if out_dir is None:
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        out_dir = desktop if os.path.isdir(desktop) else base_dir
    os.makedirs(out_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    zip_path = os.path.join(out_dir, f"noritool-diagnostic-{stamp}.zip")

    for handler in list(_logger.handlers):
        try:
            handler.flush()
        except Exception:
            pass

    lines = [f"NoriTool 진단 파일",
             f"버전: {VERSION} / GUI {globals().get('GUI_VERSION', '-')}",
             f"만든 시각: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
             f"플랫폼: {platform.platform()}",
             f"파이썬: {platform.python_version()}",
             f"프로그램 폴더: {base_dir}",
             ""]
    wins = []
    try:
        wins = find_windows()
    except Exception as e:
        lines.append(f"게임 창 목록 확인 실패: {e}")
    lines.append(f"게임 창: {len(wins)}개")
    for i, win in enumerate(wins):
        try:
            lines.append(f"  #{i + 1} 프로필={profile_name_for(i)} 제목={win.title!r} "
                         f"위치=({win.left},{win.top}) 크기={win.width}x{win.height}")
        except Exception as e:
            lines.append(f"  #{i + 1} 프로필={profile_name_for(i)} (창 정보 읽기 실패: {e})")
    lines.append("창별 프로필 설정: " + ", ".join(
        f"#{i + 1} {profile_name_for(i)}" for i in range(4)))
    lines.append("")

    included, missing = [], []
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in _DIAG_FILES:
            path = os.path.join(base_dir, name)
            if os.path.isfile(path):
                try:
                    z.write(path, name)
                    included.append(name)
                except Exception as e:
                    missing.append(f"{name} (읽기 실패: {e})")
            else:
                missing.append(name)
        cfg = _diag_sanitized_config(os.path.join(base_dir, "config.json"))
        if cfg is not None:
            z.writestr("config.json", cfg)
            included.append("config.json")
        else:
            missing.append("config.json")
        if capture and wins:
            try:
                frame, _l, _t = grab(wins[0])
                ok, buf = cv2.imencode(".png", frame)
                if ok:
                    z.writestr("current_window.png", buf.tobytes())
                    included.append("current_window.png")
                else:
                    missing.append("current_window.png (인코딩 실패)")
            except Exception as e:
                missing.append(f"current_window.png (캡처 실패: {e})")
        elif capture:
            missing.append("current_window.png (게임 창 없음)")
        lines.append("포함된 파일: " + (", ".join(included) if included else "없음"))
        lines.append("없는 파일: " + (", ".join(missing) if missing else "없음"))
        z.writestr("status.txt", "\n".join(lines) + "\n")
    return zip_path


def _global_excepthook(exc_type, exc, tb):
    """잡히지 않은 예외를 파일 로그에 남기고 프로그램이 조용히 죽지 않게 합니다."""
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        _logger.error("처리되지 않은 예외\n" + text)
        with open(os.path.join(BASE_DIR, "noritool_error.log"), "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass
    print("오류가 발생했지만 계속 실행합니다. noritool_error.log를 확인하세요.")
    print(text[-800:])


sys.excepthook = _global_excepthook
try:
    threading.excepthook = lambda args: _global_excepthook(
        args.exc_type, args.exc_value, args.exc_traceback)
except Exception:
    pass


def log_event(tag, msg, level="info"):
    """화면(print) + 파일(noritool.log)에 함께 남깁니다. tag는 '#1' 같은 창 번호입니다."""
    line = f"[{tag}] {msg}" if tag else msg
    print(line)
    try:
        getattr(_logger, level, _logger.info)(line)
    except Exception:
        pass


# 관리자 권한으로 켜면 작업 폴더가 System32 가 되어 폴더 생성이 막히므로, 이 파일이 있는 폴더로 이동
os.chdir(BASE_DIR)

# ---- 자동 업데이트 (Codex): GitHub Releases 패키지와 버전 비교 후 교체 ----
def _version_tuple(text):
    """'v3.4.0' -> (3, 4, 0). 못 읽으면 (0,)"""
    import re
    m = re.search(r"v?(\d+)\.(\d+)(?:\.(\d+))?", str(text or ""))
    if not m:
        return (0,)
    return tuple(int(x) for x in m.groups() if x is not None)


def _update_download():
    """Codex 전용 공개 GitHub Release의 업데이트 ZIP을 내려받는다."""
    import json
    import urllib.request
    headers = {
        "User-Agent": "NoriTool-Codex/" + VERSION,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    api_url = "https://api.github.com/repos/" + UPDATE_REPOSITORY + "/releases/latest"
    req = urllib.request.Request(api_url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        release = json.loads(resp.read().decode("utf-8"))
    asset = next((a for a in release.get("assets", [])
                  if a.get("name") == UPDATE_ASSET_NAME), None)
    if not asset or not asset.get("browser_download_url"):
        raise FileNotFoundError("최신 GitHub Release에 업데이트 ZIP이 없습니다")
    req = urllib.request.Request(asset["browser_download_url"], headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    if len(data) < 1000 or data[:2] != b"PK":
        raise ValueError("GitHub Release에서 받은 파일이 ZIP 형식이 아닙니다")
    return data


def _zip_entry_name(info):
    """ZIP 항목 파일명을 복원한다.

    UTF-8 플래그(0x800)가 있으면 zipfile이 이미 UTF-8로 읽는다.
    플래그가 없으면 zipfile은 파일명 바이트를 cp437로 읽으므로,
    원래 바이트를 되살려 UTF-8 -> cp949 순으로 다시 읽는다.
    (옛 패키징 도구/수동 압축에서 플래그가 빠져 한글이 깨지던 문제)
    """
    name = info.filename
    if info.flag_bits & 0x800:
        return name
    try:
        raw = name.encode("cp437")
    except UnicodeEncodeError:
        return name
    if all(b < 128 for b in raw):
        return name
    best = None
    for enc in ("utf-8", "cp949"):
        try:
            cand = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        # 한글 음절이 많을수록 원래 이름일 가능성이 높다.
        score = sum(1 for ch in cand if "\uac00" <= ch <= "\ud7a3")
        if best is None or score > best[0]:
            best = (score, cand)
    return best[1] if best and best[0] > 0 else name


def _mojibake_variants(rel):
    """정상 한글 경로가 깨져 저장됐을 때의 후보 이름들."""
    out = set()
    for enc in ("utf-8", "cp949"):
        try:
            raw = rel.encode(enc)
        except UnicodeEncodeError:
            continue
        for dec in ("cp437", "cp949", "utf-8"):
            try:
                cand = raw.decode(dec)
            except UnicodeDecodeError:
                continue
            if cand != rel:
                out.add(cand)
    return out


def _cleanup_mojibake_files(base_dir, rel_paths):
    """업데이트 항목의 깨진 이름 복사본만 정리한다.

    정상 파일이 이미 있거나 이번 업데이트로 생긴 경우에만,
    패키지 항목과 정확히 대응하는 깨진 이름 파일을 지운다.
    사용자 템플릿 등 패키지 밖 파일은 건드리지 않는다.
    """
    removed = 0
    base_real = os.path.realpath(base_dir)
    for rel in rel_paths:
        if not any(ord(ch) > 127 for ch in rel):
            continue
        dst = os.path.join(base_dir, *rel.split("/"))
        if not os.path.isfile(dst):
            continue
        for cand in _mojibake_variants(rel):
            if "/" in cand or "\\" in cand or ".." in cand.split("/"):
                # 폴더 부분까지 깨진 경우는 파일명 부분만 같은 폴더에서 찾는다.
                cand = cand.rsplit("/", 1)[-1]
            broken = os.path.join(os.path.dirname(dst), cand)
            if os.path.realpath(broken) == os.path.realpath(dst):
                continue
            if os.path.commonpath([base_real, os.path.realpath(broken)]) != base_real:
                continue
            if os.path.isfile(broken):
                try:
                    os.remove(broken)
                    removed += 1
                except OSError:
                    pass
    return removed


def _update_remote_version(zip_bytes):
    """zip 안 NoriTool.py의 VERSION 문자열을 읽는다."""
    import io, re, zipfile
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for info in zf.infolist():
            name = _zip_entry_name(info)
            if name.endswith(".py") and "/" not in name.rstrip("/").split("/", 1)[-1]:
                text = zf.read(info).decode("utf-8", errors="ignore")
                m = re.search(r'VERSION\s*=\s*"(v[\d.]+)"', text)
                if m:
                    return m.group(1)
    return None


def _apply_update_zip(zip_bytes, base_dir):
    """패키지 파일을 base_dir에 교체한다. config.json과 기존 monsters 템플릿은 보존.
    반환: 교체한 파일 수. 새 .py 문법이 깨졌으면 아무것도 바꾸지 않고 예외."""
    import io, re, stat, zipfile
    base_real = os.path.realpath(base_dir)
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        entries = []
        for info in zf.infolist():
            name = _zip_entry_name(info)  # v4.0.3 UTF-8 플래그 없는 한글명 복원
            # v4.0.2 ZIP 경로 검증: 백슬래시/절대/드라이브/UNC/.. /심볼릭링크 차단.
            # 하나라도 위험하면 일부만 적용하지 않고 업데이트 전체를 중단한다.
            if ("\\" in name or name.startswith(("/", "\\"))
                    or re.match(r"^[A-Za-z]:", name)
                    or ".." in name.split("/")):
                raise ValueError(f"안전하지 않은 업데이트 ZIP 경로: {name!r}")
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError(f"심볼릭링크 업데이트 항목 차단: {name!r}")
            if name.endswith("/"):
                continue
            rel = name.split("/", 1)[1] if "/" in name else name
            parts = [x for x in rel.split("/") if x not in ("", ".")]
            if not parts or ".." in parts:
                raise ValueError(f"안전하지 않은 업데이트 ZIP 경로: {name!r}")
            rel = "/".join(parts)
            dst_real = os.path.realpath(os.path.join(base_real, *parts))
            if os.path.commonpath([base_real, dst_real]) != base_real:
                raise ValueError(f"프로그램 폴더 밖 업데이트 경로 차단: {name!r}")
            entries.append((rel, zf.read(info)))
    # 교체 전에 새 .py 문법 검사 (깨진 업데이트로 프로그램이 죽지 않게)
    for rel, data in entries:
        if rel.endswith(".py"):
            compile(data.decode("utf-8"), rel, "exec")
    changed = 0
    for rel, data in entries:
        if rel == "config.json":
            continue  # 사용자 설정 보존
        dst = os.path.join(base_dir, *rel.split("/"))
        if os.path.commonpath([os.path.realpath(base_dir),
                                os.path.realpath(dst)]) != os.path.realpath(base_dir):
            raise ValueError(f"프로그램 폴더 밖 업데이트 경로 차단: {rel!r}")
        if rel.startswith("monsters/") and os.path.exists(dst):
            continue  # F7로 직접 딴 템플릿 보존
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst):
            with open(dst, "rb") as f:
                if f.read() == data:
                    continue
        with open(dst, "wb") as f:
            f.write(data)
        changed += 1
    removed = _cleanup_mojibake_files(base_dir, [rel for rel, _ in entries])
    if removed:
        print(f"자동 업데이트: 깨진 이름 파일 {removed}개 정리")
    return changed


def _exe_update_action(remote, current, frozen, pyw_found):
    """업데이트 판단: 'none'(최신) / 'apply_py' / 'apply_exe' / 'notice_only'."""
    if not remote or _version_tuple(remote) <= _version_tuple(current):
        return "none"
    if not frozen:
        return "apply_py"
    return "apply_exe" if pyw_found else "notice_only"


def _find_pyw():
    """pyw.exe 경로를 찾는다. 없으면 None."""
    import shutil
    for cand in (r"C:\Windows\pyw.exe", shutil.which("pyw"), shutil.which("pyw.exe")):
        if cand and os.path.exists(cand):
            return cand
    return None


def _launch_updated_py(pyw, script):
    """업데이트된 .py를 pyw로 관리자 권한 실행. 성공하면 True."""
    params = '-3 "%s" --noritool-updated' % script
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", pyw, params, BASE_DIR, 1)
        return int(rc) > 32
    except Exception:
        return False


def check_auto_update():
    """시작 시 자동 업데이트. 실패해도 기존 파일로 계속 실행한다.
    exe(frozen) 모드: zip을 exe 옆에 풀고(config·사용자 템플릿 보존)
    업데이트된 .py를 pyw 관리자 권한으로 실행한 뒤 exe는 종료한다.
    파이썬이 없거나 실행 실패하면 기존 exe로 계속 실행하고 안내를 남긴다."""
    if not AUTO_UPDATE or os.environ.get("NORITOOL_UPDATED") \
            or "--noritool-updated" in sys.argv:
        return
    try:
        data = _update_download()
        remote = _update_remote_version(data)
        frozen = bool(getattr(sys, "frozen", False))
        pyw = _find_pyw() if frozen else None
        action = _exe_update_action(remote, VERSION, frozen, bool(pyw))
        if action == "none":
            print(f"자동 업데이트: 최신 버전입니다 ({VERSION})")
            return
        print(f"자동 업데이트: 새 버전 {remote} 발견 (현재 {VERSION})")
        if action == "notice_only":
            msg = (f"새 버전 {remote}이 있습니다 (현재 {VERSION}).\n"
                   "파이썬(pyw)을 찾지 못해 exe에서 자동 업데이트를 못 했습니다. "
                   "기존 exe로 계속 실행합니다.\n"
                   "https://github.com/" + UPDATE_REPOSITORY + "/releases/latest")
            try:
                ctypes.windll.user32.MessageBoxW(0, msg, "NoriTool 업데이트", 0x40)
            except Exception:
                print(msg)
            return
        changed = _apply_update_zip(data, BASE_DIR)
        print(f"자동 업데이트: {changed}개 파일 교체 완료, 재시작합니다")
        os.environ["NORITOOL_UPDATED"] = "1"
        if action == "apply_exe":
            scripts = [os.path.join(BASE_DIR, n) for n in os.listdir(BASE_DIR)
                       if n.lower().endswith(".py")]
            if scripts and _launch_updated_py(pyw, scripts[0]):
                print("자동 업데이트: 새 버전 .py를 실행했습니다. exe를 종료합니다.")
                sys.exit(0)
            msg = (f"새 버전 {remote} 파일을 받았지만 실행에 실패했습니다. "
                   "기존 exe로 계속 실행합니다.")
            try:
                ctypes.windll.user32.MessageBoxW(0, msg, "NoriTool 업데이트", 0x40)
            except Exception:
                print(msg)
            return
        script = os.path.abspath(__file__)
        os.execv(sys.executable, [sys.executable, script] + sys.argv[1:])
    except SystemExit:
        raise
    except Exception as e:
        print(f"자동 업데이트 실패 (기존 파일로 계속 실행): {e}")


load_config()  # config.json이 있으면 기본값 위에 적용
apply_telegram_settings_file()  # v3.8.1 옆 폴더 telegram_settings.json 자동 반영
check_auto_update()

try:
    ctypes.windll.user32.SetProcessDPIAware()  # 배율 125%, 150% 환경 좌표 어긋남 방지
except Exception:
    pass


# ---- 윈도우 SendInput 으로 마우스 직접 제어 (게임이 pyautogui 이동을 무시할 때 대비) ----
class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", _INPUT_UNION)]


MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000


def _send_mouse(flags, dx=0, dy=0):
    inp = INPUT()
    inp.type = 0  # INPUT_MOUSE
    inp.u.mi = MOUSEINPUT(dx, dy, 0, flags, 0, 0)
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def move_mouse(x, y):
    """모니터 전체(여러 대 포함) 절대 좌표로 커서를 즉시 이동"""
    u = ctypes.windll.user32
    vx, vy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
    vw, vh = u.GetSystemMetrics(78), u.GetSystemMetrics(79)
    nx = int((x - vx) * 65535 / (vw - 1))
    ny = int((y - vy) * 65535 / (vh - 1))
    _send_mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, nx, ny)


def smooth_move(x, y, steps=None):
    """현재 위치에서 목표까지 여러 번에 나눠 이동 (게임이 이동 이벤트를 놓치지 않게)"""
    x, y = int(round(float(x))), int(round(float(y)))
    steps = int(steps or MOVE_STEPS)
    cx, cy = pyautogui.position()
    if abs(cx - x) <= 3 and abs(cy - y) <= 3:
        return
    for i in range(1, steps + 1):
        move_mouse(int(cx + (x - cx) * i / steps), int(cy + (y - cy) * i / steps))
        time.sleep(0.005)
    # v3.7.9: 실제로 목표에 갔는지 확인하고, 어긋나면 SetCursorPos로 보정
    try:
        px, py = pyautogui.position()
        if abs(px - x) > 3 or abs(py - y) > 3:
            ctypes.windll.user32.SetCursorPos(x, y)
            time.sleep(0.01)
            move_mouse(x, y)
    except Exception:
        pass


# ---- SendInput 키 입력 (v2.2: 스캔 코드) ----
# 게이지 키(alt+1)는 SendInput(윈도우 API)으로 직접 보냅니다.
# v2.2에서 바꾼 점: 가상 키(VK)만 보내던 방식에서 하드웨어 스캔 코드 방식으로 바꿨습니다.
# 직접 alt+1을 누르면 게이지가 차는데 프로그램이 누르면 안 찼습니다.
# 게임이 DirectInput으로 키보드를 읽으면 VK만으로는 입력이 닿지 않기 때문입니다.
# 스캔 코드는 MapVirtualKeyW로 VK를 하드웨어 스캔 코드로 바꾸어
# KEYEVENTF_SCANCODE와 함께 보내므로, 실제 키보드를 누른 것과 같은 입력이 됩니다.
# 스캔 코드를 쓸 때는 wVk=0, wScan=스캔 코드로 보내야 합니다 (Windows 규칙).
# KEYEVENTF_EXTENDEDKEY는 오른쪽 Alt/Ctrl, 방향키, Home/End/PgUp/PgDn, Insert/Delete
# 같은 확장 키에만 붙입니다. 왼쪽 Alt(VK_MENU, 스캔 0x38)는 확장 키가 아니므로
# 붙이지 않습니다. 붙이면 오른쪽 Alt(AltGr)로 해석돼 다른 입력이 될 수 있습니다.
# 한 방법이 실패하면 스캔 코드 -> VK -> keyboard 패키지 -> pyautogui 순으로 대신 누릅니다.
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
MAPVK_VK_TO_VSC = 0
# 스캔 코드로 보낼 때 확장 플래그가 필요한 가상 키 (방향키 등). 왼쪽 Alt/Ctrl/Shift는 제외.
_EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E,
                 0x5B, 0x5C, 0x5D, 0x6F}
_KEY_METHODS = ("scancode", "vk", "keyboard", "pyautogui")
_VK_NAMES = {
    "alt": 0x12, "menu": 0x12, "ctrl": 0x11, "control": 0x11, "shift": 0x10,
    "space": 0x20, "enter": 0x0D, "esc": 0x1B, "escape": 0x1B, "tab": 0x09,
    "backspace": 0x08, "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25,
    "right": 0x27, "capslock": 0x14,
}


def _key_name_to_vk(name):
    """'alt', '1', 'a', 'f5' 같은 키 이름을 가상 키 코드로 바꿉니다."""
    key = str(name).strip().lower()
    if key in _VK_NAMES:
        return _VK_NAMES[key]
    if len(key) == 1 and key.isalnum():
        return ord(key.upper())
    if key.startswith("f") and key[1:].isdigit():
        n = int(key[1:])
        if 1 <= n <= 24:
            return 0x6F + n
    return None


def _scan_code(vk):
    """가상 키 코드를 하드웨어 스캔 코드와 확장 플래그 여부로 바꿉니다.
    MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)가 0을 돌려주면 변환할 수 없는 키입니다."""
    try:
        scan = ctypes.windll.user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    except Exception:
        return 0, False
    return int(scan), vk in _EXTENDED_VKS


def _send_key_input(vk, keyup=False, method=None):
    """가상 키 하나를 SendInput으로 보냅니다. method가 없으면 GAUGE_KEY_METHOD을 씁니다.
    "scancode": wVk=0, wScan=스캔 코드, KEYEVENTF_SCANCODE (+확장 키면 EXTENDEDKEY).
    "vk": 기존 방식, wVk=가상 키, wScan=0.
    SendInput이 1을 돌려주면 주입은 성공한 것입니다. 게임이 그 입력을 받아들였는지는
    SendInput 반환값만으로는 알 수 없습니다 (게이지가 차는지로 확인해야 합니다)."""
    method = (method or GAUGE_KEY_METHOD or "scancode").strip().lower()
    if method not in ("scancode", "vk"):
        method = "scancode"
    if method == "scancode":
        scan, extended = _scan_code(vk)
        if not scan:
            return False
        flags = KEYEVENTF_SCANCODE
        if extended:
            flags |= KEYEVENTF_EXTENDEDKEY
        if keyup:
            flags |= KEYEVENTF_KEYUP
        inp = INPUT()
        inp.type = 1  # INPUT_KEYBOARD
        # v3.7.9: wVk도 함께 채웁니다. 일부 DirectInput 게임은 wVk=0인
        # 스캔 코드 입력을 무시해 전투 키(F1/Q/E/R/ESC)가 안 먹었습니다.
        inp.u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    else:
        flags = KEYEVENTF_KEYUP if keyup else 0
        if vk in _EXTENDED_VKS:  # 방향키 등 확장 키 (v3.9.8)
            flags |= KEYEVENTF_EXTENDEDKEY
        inp = INPUT()
        inp.type = 1  # INPUT_KEYBOARD
        inp.u.ki = KEYBDINPUT(vk, 0, flags, 0, 0)
    try:
        return ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) == 1
    except Exception:
        return False


def _send_combo_keyboard(names, hold=0.05):
    """keyboard 패키지로 키 조합을 누릅니다. 패키지가 없으면 False."""
    if keyboard is None:
        return False
    try:
        for k in names:
            keyboard.press(k)
        time.sleep(hold)
        for k in reversed(names):
            keyboard.release(k)
        return True
    except Exception:
        return False


def _send_combo_pyautogui(names, hold=0.05):
    """pyautogui.hotkey로 키 조합을 누릅니다. 마지막 폴백입니다.
    pyautogui는 가상 키 방식이라 게임에 안 닿을 수 있지만, 다른 방법이
    아예 없을 때보다 낫습니다."""
    try:
        pyautogui.hotkey(*[str(n).lower() for n in names], interval=hold)
        return True
    except Exception:
        return False


def press_key_vk(vk, hold=0.05, method=None):
    """가상 키 코드 하나를 SendInput으로 눌렀다 뗍니다. 성공하면 True."""
    try:
        if not _send_key_input(vk, keyup=False, method=method):
            return False
        time.sleep(hold)
        return _send_key_input(vk, keyup=True, method=method)
    except Exception:
        return False


def send_key_combo(names, hold=0.05, method=None):
    """['alt', '1'] 같은 키 조합을 누릅니다. 성공하면 True.
    method가 없으면 GAUGE_KEY_METHOD("scancode" 기본)을 씁니다.
    "keyboard"/"pyautogui"를 지정하면 그 패키지로 바로 누릅니다.
    SendInput 방식("scancode"/"vk")은 누르는 키마다 반환값을 확인하고,
    하나라도 실패하면 이미 누른 키를 떼고 False를 돌려줍니다."""
    method = (method or GAUGE_KEY_METHOD or "scancode").strip().lower()
    if method not in _KEY_METHODS:
        method = "scancode"
    if method == "keyboard":
        return _send_combo_keyboard(names, hold)
    if method == "pyautogui":
        return _send_combo_pyautogui(names, hold)
    vks = []
    for name in names:
        vk = _key_name_to_vk(name)
        if vk is None:
            return False
        vks.append(vk)
    try:
        for i, vk in enumerate(vks):
            if not _send_key_input(vk, keyup=False, method=method):
                for done in reversed(vks[:i]):
                    _send_key_input(done, keyup=True, method=method)
                return False
        time.sleep(hold)
        for vk in reversed(vks):
            _send_key_input(vk, keyup=True, method=method)
        return True
    except Exception:
        return False


def send_battle_key(key, hold=None):
    """전투 키 하나를 확실하게 보냅니다. (v3.7.9)

    진단(v3.7.8): 3부대 판정·목표·키 입력 로그는 정상인데 실화면에서
    F1/Q/E/R/1/ESC 어느 것도 게임에 안 먹었습니다. SendInput 반환값은
    성공이라 주입 자체는 됐고, 게임이 그 형식을 무시한 것으로 봅니다.
    그래서 한 키를 스캔 코드 방식과 VK 방식으로 이어서 두 번 보냅니다.
    Q/E/R 반복·부대 선택은 두 번 눌려도 해가 없고, F1(굉뇌)도 쿨다운 중
    재입력은 무시됩니다. 한 방식이라도 주입에 성공하면 (True, 방식들)을
    돌려주고, 둘 다 실패하면 keyboard -> pyautogui 순으로 폴백합니다."""
    hold = min(float(BATTLE_KEY_HOLD if hold is None else hold), 0.12)
    _m = str(globals().get("BATTLE_KEY_METHOD", "scancode")).strip().lower()
    _methods = {"scancode": ("scancode", "vk"), "vk": ("vk", "scancode"), "both": ("scancode", "vk")}.get(_m, ("scancode", "vk"))
    if _m == "both" and str(key).lower() not in ("esc", "1", "h"):
        _sent = [m for m in _methods if send_key_combo([key], hold=hold, method=m)]
        if _sent:
            return True, "+".join(_sent)
    for method in _methods:
        if send_key_combo([key], hold=hold, method=method):
            return True, method
    for method in ("keyboard", "pyautogui"):
        if send_key_combo([key], hold=hold, method=method):
            return True, method
    return False, "실패"


def hold_battle_keys(names, duration):
    """키들을 duration초 동안 누른 상태로 유지합니다. (v3.7.9 방향키 화면 이동)
    send_battle_key와 같은 이유로 스캔 코드+VK 두 방식으로 누르고 뗍니다."""
    vks = [vk for vk in (_key_name_to_vk(n) for n in names) if vk is not None]
    if not vks:
        return False, "실패"
    _m = str(globals().get("BATTLE_KEY_METHOD", "scancode")).strip().lower()
    _methods = ("vk", "scancode") if _m == "vk" else ("scancode", "vk")
    chosen = []
    for method in _methods:
        if all(_send_key_input(vk, keyup=False, method=method) for vk in vks):
            chosen.append(method)
            if _m != "both":
                break
        else:
            for vk in reversed(vks):
                _send_key_input(vk, keyup=True, method=method)
    if not chosen:
        return False, "실패"
    try:
        time.sleep(max(0.05, float(duration)))
    finally:
        for method in chosen:
            for vk in reversed(vks):
                _send_key_input(vk, keyup=True, method=method)
    return True, "+".join(chosen)


def pan_keys_for_target(ratio=None, uv=None):
    """목표 방향의 방향키 목록. 화면 밖뿐 아니라 가장자리 목표도 포함합니다. (v3.8.1)
    ratio(본화면 비율)를 우선 보고, 없으면 uv(미니맵 뷰포트 비율)로 판단합니다."""
    keys = []
    if ratio is not None:
        x, y = float(ratio[0]), float(ratio[1])
        left, top, right, bottom = (float(v) for v in BATTLE_EDGE_MARGIN)
        if x < left:
            keys.append("left")
        elif x > right:
            keys.append("right")
        if y < top:
            keys.append("up")
        elif y > bottom:
            keys.append("down")
        return keys
    if uv is not None:
        u, v = float(uv[0]), float(uv[1])
        if u < 0.18:
            keys.append("left")
        elif u > 0.82:
            keys.append("right")
        if v < 0.16:
            keys.append("up")
        elif v > 0.74:
            keys.append("down")
    return keys


def battle_target_needs_pan(target):
    """목표가 뷰포트 밖이거나 화면 가장자리라 화면 이동이 필요한지. (v3.8.1)
    diag8 미니맵 목표 (0.11,0.46)은 outside=False였지만 왼쪽 가장자리라
    그대로 시전하면 몬스터가 화면 밖에 있어 허공에 스킬이 나갑니다."""
    if not target:
        return False
    if target.get("outside"):
        return True
    return bool(pan_keys_for_target(ratio=target.get("ratio")))


def camera_pan_plan(ratio):
    """목표를 화면 중앙(BATTLE_CURSOR_RATIO)으로 가져오는 방향키 계획. (v3.8.7)

    반환: [(키, 누르는 시간초), ...]. 목표가 중앙 허용범위 안이면 빈 목록.
    시간은 벗어난 비율 / 실측 속도(BATTLE_PAN_SPEED) * 게인으로 계산합니다.
    diag13 목표 (0.23,0.23): left 약 0.34초 + up 약 0.33초가 나옵니다.
    예전 고정 0.25초 한 번으로는 중앙까지 못 갔습니다."""
    if not ratio:
        return []
    cx, cy = (float(v) for v in BATTLE_CURSOR_RATIO)
    tol_x, tol_y = (float(v) for v in BATTLE_CENTER_TOLERANCE)
    spd_x, spd_y = (max(0.05, float(v)) for v in BATTLE_PAN_SPEED)
    dx, dy = float(ratio[0]) - cx, float(ratio[1]) - cy
    plan = []
    if abs(dx) > tol_x:
        hold = min(float(BATTLE_PAN_MAX_HOLD),
                   max(float(BATTLE_PAN_MIN_HOLD),
                       abs(dx) / spd_x * float(BATTLE_PAN_GAIN)))
        plan.append(("left" if dx < 0 else "right", round(hold, 3)))
    if abs(dy) > tol_y:
        hold = min(float(BATTLE_PAN_MAX_HOLD),
                   max(float(BATTLE_PAN_MIN_HOLD),
                       abs(dy) / spd_y * float(BATTLE_PAN_GAIN)))
        plan.append(("up" if dy < 0 else "down", round(hold, 3)))
    return plan


def target_off_center(ratio):
    """목표가 화면 중앙 허용범위 밖에 있어 카메라 이동이 필요한지. (v3.8.7)"""
    return bool(camera_pan_plan(ratio))


def battle_target_is_edge(target):
    """목표가 화면 가장자리에 잘려 있어 카메라를 그 방향으로 옮겨야 하는지. (v4.0.0)

    target은 목표 dict({"ratio", "edge", "outside"})나 비율 튜플입니다.
    HP바 무리에 edge 표시가 있거나(상단 y<0.15·우측 x>0.85 등 잘린 바),
    비율이 BATTLE_EDGE_MARGIN 밖이면 가장자리 목표로 봅니다. 제외 대상이
    아니라 카메라 이동 대상입니다."""
    if not target:
        return False
    if isinstance(target, dict):
        if target.get("edge") or target.get("outside"):
            return True
        ratio = target.get("ratio")
    else:
        ratio = target
    if not ratio:
        return False
    x, y = float(ratio[0]), float(ratio[1])
    left, top, right, bottom = (float(v) for v in BATTLE_EDGE_MARGIN)
    e_left, e_top, e_right, e_bottom = (
        float(v) for v in BATTLE_EDGE_TARGET_RATIO)
    return (x < max(left, e_left) or x > min(right, e_right)
            or y < max(top, e_top) or y > min(bottom, e_bottom))


def predicted_ratio_after_pan(ratio, plan, speed=None):
    """카메라 이동 뒤 목표가 있을 것으로 예상되는 본화면 비율. (v4.0.0)

    카메라를 목표 방향으로 옮기면 목표는 화면에서 반대 방향으로 그만큼
    이동합니다. 이동 뒤 커서를 맵 중앙에 고정하지 않고 이 예측 위치(목표
    위)에 두기 위함입니다. 재판정에서 실제 위치로 다시 맞춥니다."""
    if not ratio:
        return None
    x, y = float(ratio[0]), float(ratio[1])
    spd_x, spd_y = (max(0.05, float(v))
                    for v in (speed or BATTLE_PAN_SPEED_MEASURED))
    for name, hold in plan or []:
        if name == "right":
            x -= float(hold) * spd_x
        elif name == "left":
            x += float(hold) * spd_x
        elif name == "down":
            y -= float(hold) * spd_y
        elif name == "up":
            y += float(hold) * spd_y
    return (min(max(x, 0.03), 0.97), min(max(y, 0.05), 0.82))


def hold_battle_keys_timed(plan):
    """(키, 시간) 계획대로 방향키를 누르고 축마다 따로 뗍니다. (v3.8.7)
    대각선 이동에서 가로/세로 필요 시간이 다를 때 짧은 축을 먼저 뗍니다."""
    items = [(n, max(0.05, float(t))) for n, t in (plan or [])
             if _key_name_to_vk(n) is not None]
    if not items:
        return False, "실패"
    _m = str(globals().get("BATTLE_KEY_METHOD", "scancode")).strip().lower()
    _methods = ("vk", "scancode") if _m == "vk" else ("scancode", "vk")
    chosen = []
    for method in _methods:
        if all(_send_key_input(_key_name_to_vk(n), keyup=False, method=method)
               for n, _t in items):
            chosen.append(method)
            if _m != "both":
                break
        else:
            for n, _t in reversed(items):
                _send_key_input(_key_name_to_vk(n), keyup=True, method=method)
    if not chosen:
        return False, "실패"
    _released = set()
    try:
        elapsed = 0.0
        for name, hold in sorted(items, key=lambda kv: kv[1]):
            if hold > elapsed:
                time.sleep(hold - elapsed)
                elapsed = hold
            for method in chosen:
                _send_key_input(_key_name_to_vk(name), keyup=True, method=method)
            _released.add(name)
    finally:
        for name, _t in reversed(items):
            if name not in _released:
                for method in chosen:
                    _send_key_input(_key_name_to_vk(name), keyup=True, method=method)
    return True, "+".join(chosen)


def pan_camera_to_target(win, ratio, gain_scale=1.0):
    """카메라를 목표 쪽으로 옮겨 목표가 화면 안쪽에 오게 합니다. (v3.8.7)
    반환: (계획 [(키,초)], 총 시간, 방식). v4.0.0부터 이동 뒤 커서는 맵
    중앙에 고정하지 않고 이동량으로 예측한 목표 위치 위에 둡니다.
    gain_scale<1이면 그만큼만 이동합니다 (방향이 뒤집혀 진동할 때)."""
    plan = camera_pan_plan(ratio)
    if gain_scale != 1.0:
        plan = [(n, round(max(0.05, t * float(gain_scale)), 3))
                for n, t in plan]
    if not plan:
        if ratio:
            move_cursor_to_ratio(win, ratio)
        return [], 0.0, "-"
    method_used = "-"
    if activate_window(win):
        _ok, method_used = hold_battle_keys_timed(plan)
    predicted = predicted_ratio_after_pan(ratio, plan)
    if predicted:
        move_cursor_to_ratio(win, predicted)
    return plan, max(t for _n, t in plan), method_used


def viewport_point_error(judge, point):
    """미니맵 뷰포트 중심과 목표 지점의 차이 (뷰포트 크기 단위). (v3.9.1)

    point: 미니맵 영역 안 좌표 (x, y). 반환 (ex, ey) — ex>0이면 목표가
    뷰포트 중심보다 오른쪽, ey>0이면 아래쪽이라 카메라를 그 방향으로
    옮기면 뷰포트 중심이 목표에 가까워집니다. 뷰포트/목표가 없으면 None."""
    if not judge or not judge.get("viewport") or not point:
        return None
    vx1, vy1, vx2, vy2 = (float(v) for v in judge["viewport"])
    vw, vh = max(1.0, vx2 - vx1), max(1.0, vy2 - vy1)
    ex = (float(point[0]) - (vx1 + vx2) / 2.0) / vw
    ey = (float(point[1]) - (vy1 + vy2) / 2.0) / vh
    return ex, ey


def viewport_align_error(judge, cluster):
    """미니맵 뷰포트 중심과 몬스터 무리 중심의 차이 (뷰포트 크기 단위). (v3.9.0)
    E·R 반복 단계에서만 씁니다. 오프닝 전에는 map_center_error를 씁니다."""
    return viewport_point_error(judge, cluster)


def map_center_point(judge):
    """미니맵 마름모(맵) 중앙 좌표 (미니맵 영역 안 좌표).
    미니맵 ROI에는 상단 장식 패널도 포함되므로 ROI 기하학적 중앙이 아니라
    실제 마름모 중심(약 x=0.50, y=0.64)을 사용합니다. diag21:35의 ROI 중앙
    (0.50, 0.50)은 맵 중심보다 위쪽이라 카메라가 덜 이동하고 오프닝이 빨랐음."""
    if not judge or not judge.get("roi"):
        return None
    x1, y1, x2, y2 = (float(v) for v in judge["roi"])
    return ((x2 - x1) * 0.50, (y2 - y1) * 0.64)


def map_center_error(judge):
    """뷰포트 중심과 맵 중앙의 차이 (뷰포트 크기 단위). (v3.9.1)
    오프닝 전 카메라 이동용: 이 오차가 0이면 화면이 맵 중앙을 비춥니다."""
    return viewport_point_error(judge, map_center_point(judge))


def viewport_point_align_plan(judge, point, gain=None, max_hold=None):
    """뷰포트 중심을 목표 지점에 맞추는 방향키 계획. (v3.9.1)

    반환: (계획 [(키,초)], 오차 (ex,ey) 또는 None, 정렬완료 여부).
    시간은 오차(뷰포트 크기 단위)/실측 속도(BATTLE_PAN_SPEED)에 게인을
    곱해 계산합니다. 상한은 기본 VIEWPORT_ALIGN_MAX_HOLD(0.35초, E·R 반복을
    오래 멈추지 않기 위함)이고, 오프닝 전 맵 중앙 이동은 max_hold로 더 크게
    줘서 한 번에 중앙까지 갑니다."""
    err = viewport_point_error(judge, point)
    if err is None:
        return [], None, False
    ex, ey = err
    tol_x, tol_y = (float(v) for v in VIEWPORT_ALIGN_TOLERANCE)
    if abs(ex) <= tol_x and abs(ey) <= tol_y:
        return [], err, True
    g = float(VIEWPORT_ALIGN_GAIN if gain is None else gain)
    cap = float(VIEWPORT_ALIGN_MAX_HOLD if max_hold is None else max_hold)
    # 오차 단위가 뷰포트 크기이므로 본화면 비율 속도가 아닌 뷰포트 속도를 씁니다.
    spd_x, spd_y = (max(0.05, float(v)) for v in VIEWPORT_PAN_SPEED)
    plan = []
    if abs(ex) > tol_x:
        hold = min(cap,
                   max(float(VIEWPORT_ALIGN_MIN_HOLD), abs(ex) / spd_x * g))
        plan.append(("right" if ex > 0 else "left", round(hold, 3)))
    if abs(ey) > tol_y:
        hold = min(cap,
                   max(float(VIEWPORT_ALIGN_MIN_HOLD), abs(ey) / spd_y * g))
        plan.append(("down" if ey > 0 else "up", round(hold, 3)))
    return plan, err, False


def viewport_align_plan(judge, cluster, gain=None):
    """뷰포트 중심을 몬스터 무리에 맞추는 방향키 계획. (v3.9.0, E·R 반복용)"""
    return viewport_point_align_plan(judge, cluster, gain=gain)


def map_center_align_plan(judge, gain=None, max_hold=None):
    """뷰포트 중심을 맵 중앙에 맞추는 방향키 계획. (v3.9.1, 오프닝 전)
    기본 상한은 BATTLE_PAN_MAX_HOLD(0.75초): 오프닝 전에는 반복 스킬을
    멈추는 문제가 없어 오차만큼 한 번에 이동합니다 (게인 0.9라 과이동 방지)."""
    if max_hold is None:
        max_hold = float(BATTLE_PAN_MAX_HOLD)
    return viewport_point_align_plan(judge, map_center_point(judge),
                                     gain=gain, max_hold=max_hold)


def viewport_align_gain_next(prev_err, err, gain):
    """오차 부호가 뒤집히면(과이동) 게인을 절반으로 줄입니다. (v3.9.0 진동 방지)"""
    g = float(gain)
    if prev_err and err:
        for a, b in zip(prev_err, err):
            if a and b and (a > 0) != (b > 0) and abs(b) >= abs(a) * 0.5:
                g = max(0.20, g * 0.5)
                break
    return g


def pan_viewport_to_point(win, judge, point, gain=None, max_hold=None,
                          ratio_hint=None, keep_cursor=False):
    """뷰포트 중심이 목표 지점에 맞도록 한 번 이동합니다. (v3.9.1)
    반환: (계획, 오차, 정렬완료, 방식). 이동 뒤 커서: ratio_hint(목표 본화면
    비율)가 있으면 예측한 목표 위치 위(v4.0.0, 중앙 고정 금지), keep_cursor면
    그대로 두고(목표 재탐색 중), 둘 다 없으면 맵 중앙(오프닝 전 기본 틀)."""
    plan, err, aligned = viewport_point_align_plan(judge, point, gain=gain,
                                                   max_hold=max_hold)
    if aligned or not plan:
        return plan, err, aligned, "-"
    method_used = "-"
    if activate_window(win):
        _ok, method_used = hold_battle_keys_timed(plan)
    if ratio_hint:
        # 뷰포트 단위 이동량은 본화면 비율 이동량과 거의 같습니다 (세로는
        # 전투 영역 높이만큼 축소). 예측 위치에 커서를 두고 재판정으로 맞춥니다.
        _spd = (float(VIEWPORT_PAN_SPEED[0]),
                float(VIEWPORT_PAN_SPEED[1]) * 0.80)
        predicted = predicted_ratio_after_pan(ratio_hint, plan, speed=_spd)
        if predicted:
            move_cursor_to_ratio(win, predicted)
    elif not keep_cursor:
        move_cursor_to_battle_center(win)
    return plan, err, False, method_used


def pan_viewport_to_cluster(win, judge, cluster, gain=None, ratio_hint=None):
    """뷰포트 중심이 몬스터 무리에 맞도록 한 번 이동합니다. (v3.9.0, E·R 반복용)"""
    return pan_viewport_to_point(win, judge, cluster, gain=gain,
                                 ratio_hint=ratio_hint)


def pan_viewport_to_map_center(win, judge, gain=None, keep_cursor=False):
    """뷰포트 중심이 맵 중앙에 맞도록 한 번 이동합니다. (v3.9.1, 오프닝 전)"""
    return pan_viewport_to_point(win, judge, map_center_point(judge), gain=gain,
                                 max_hold=float(BATTLE_PAN_MAX_HOLD),
                                 keep_cursor=keep_cursor)


def pan_battle_camera(win, u, v, ratio=None):
    """목표 무리가 화면 밖/가장자리면 그 방향으로 화면을 옮깁니다.

    사용자 확인: 좌하단 미니맵은 클릭이 안 먹습니다. 화면 이동은 방향키나
    마우스 가장자리로 해야 합니다. v3.8.7부터 고정 펄스가 아니라 목표가
    화면 중앙에 오도록 벗어난 만큼 비례해 누릅니다. 반환: (방향키 목록,
    누른 시간, 방식)."""
    if ratio is None:
        ratio = (min(0.95, max(0.05, float(u))),
                 min(0.80, max(0.08, float(v))))
    plan, hold, method_used = pan_camera_to_target(win, ratio)
    return [n for n, _t in plan], hold, method_used


def center_pan_keys(judge):
    """미니맵 뷰포트가 맵(마름모) 중간에서 벗어난 방향의 방향키. (v3.8.5)
    사용자 루틴: 전투 들어가면 맵 중간으로 화면을 한 번 옮기고 오프닝.
    뷰포트를 못 찾으면 빈 목록(화면 이동 없이 중앙 커서로 오프닝)."""
    if not judge or not judge.get("viewport"):
        return []
    x1, y1, x2, y2 = judge["roi"]
    rw, rh = max(1, x2 - x1), max(1, y2 - y1)
    vx1, vy1, vx2, vy2 = judge["viewport"]
    dx = (vx1 + vx2) / 2.0 - rw * 0.50
    dy = (vy1 + vy2) / 2.0 - rh * 0.50
    keys = []
    if dx < -rw * 0.10:
        keys.append("right")
    elif dx > rw * 0.10:
        keys.append("left")
    if dy < -rh * 0.12:
        keys.append("down")
    elif dy > rh * 0.12:
        keys.append("up")
    return keys


def pan_opposite(keys, locked):
    """이미 쓴 방향과 반대 방향키가 섞였는지 (좌우 진동 방지, v3.8.5)."""
    opp = {"left": "right", "right": "left", "up": "down", "down": "up"}
    return any(opp.get(k) in (locked or ()) for k in (keys or ()))


# ---- 창 크기 스케일 (v2) ----
# 픽셀 단위 설정값은 1280px 너비 창 기준입니다. 창이 크거나 작으면 비율로 바꿉니다.
SCALE_REF_W = 1280


def scale_factor(width):
    """창 너비 기준 스케일 (1280px = 1.0, 0.5~2.0으로 제한)."""
    try:
        return max(0.5, min(2.0, float(width) / SCALE_REF_W))
    except Exception:
        return 1.0


def scaled_px(value, width):
    """픽셀 설정값을 창 너비에 맞게 바꾼 값 (최소 1)."""
    return max(1, int(round(value * scale_factor(width))))


# ---- 창별 상태 (v2) ----
# 예전에는 last_click / failed_spots / last_candidates 등을 전역으로 하나만 써서
# 여러 창이 번갈아 처리될 때 서로 오염됐습니다. 이제 창 핸들마다 따로 둡니다.
def _new_window_state():
    return {
        "last_click": (0, 0, 0.0),   # x, y, time
        "last_best_score": 0.0,      # 마지막 탐색 최고 유사도 / 색 탐지 후보 수
        "last_mask": None,           # 색 탐지 디버그용 마스크
        "last_boxes": [],            # 색 탐지 후보 박스
        "last_candidates": [],       # (거리, cx, cy, box) 가까운 순
        "failed_spots": [],          # 이름표가 없었던 자리 (절대좌표 x, y, 시각)
        "last_burning": [],          # 불길에 싸여 건너뛴 덩어리 (디버그용)
    }


_window_states = {}


def window_key(win=None, idx=None):
    """창을 구분할 키: 윈도우 핸들이 있으면 핸들, 없으면 창 위치, 그것도 없으면 번호."""
    if win is not None:
        handle = getattr(win, "_hWnd", None)
        if handle is not None:
            return handle
        return (getattr(win, "left", 0), getattr(win, "top", 0),
                getattr(win, "width", 0), getattr(win, "height", 0))
    return ("idx", idx if idx is not None else 0)


def window_state(win=None, idx=None):
    """해당 창의 상태 dict를 반환합니다. 없으면 새로 만듭니다."""
    return _window_states.setdefault(window_key(win, idx), _new_window_state())


def prune_window_states(alive_keys):
    """닫힌 창의 상태를 지웁니다."""
    for key in list(_window_states):
        if key not in alive_keys:
            del _window_states[key]


pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.02

running = False
# 창별 상태는 window_state(win) dict에 있습니다. (v2: 전역 공유 상태 제거)
# 예전 전역 이름(last_click 등)은 더 이상 쓰지 않습니다.


def find_windows():
    """거상 창을 모두 찾아 왼쪽 위치 순서(#1, #2 ...)로 반환. 도우미 창은 제외."""
    cands = [w for w in gw.getWindowsWithTitle(WINDOW_TITLE)
             if w.width > 200 and w.height > 200 and not w.isMinimized and "도우미" not in w.title]
    exact = [w for w in cands if w.title.strip().lower() == WINDOW_TITLE.lower()]
    wins = exact or cands
    wins.sort(key=lambda w: (w.left, w.top))
    return wins


def arrange_positions(sizes, screen_w, gap=4):
    """창 크기 목록을 겹치지 않는 배치 좌표로 바꿉니다. (v3.6, 3클라 영상 학습)

    수동 3클라 운영은 창을 겹쳐 포만감만 보이게 두지만, 이 프로그램은
    창 영역을 캡처하므로 겹치면 아래 창 탐지가 가려집니다. 왼쪽부터
    한 줄로 놓고 화면 폭을 넘으면 다음 줄로 내립니다. 순서를 유지하므로
    본캐 창을 가장 왼쪽에 둔 상태로 정렬하면 #1이 그대로 본캐입니다.
    """
    pos = []
    x = y = 0
    row_h = 0
    for w, h in sizes:
        if x > 0 and x + w > screen_w:
            x = 0
            y += row_h + gap
            row_h = 0
        pos.append((x, y))
        x += w + gap
        row_h = max(row_h, h)
    return pos


def arrange_windows():
    """거상 창들을 겹치지 않게 자동 정렬합니다. 정렬한 창 수를 반환."""
    wins = find_windows()[:MAX_WINDOWS]
    if not wins:
        print("창 정렬: 거상 창이 없습니다")
        return 0
    try:
        screen_w = int(ctypes.windll.user32.GetSystemMetrics(0)) or 1920
    except Exception:
        screen_w = 1920
    positions = arrange_positions([(w.width, w.height) for w in wins], screen_w)
    done = 0
    for win, (x, y) in zip(wins, positions):
        try:
            hwnd = _hwnd(win)
            if hwnd:
                # SWP_NOSIZE | SWP_NOZORDER
                ctypes.windll.user32.SetWindowPos(hwnd, 0, int(x), int(y), 0, 0, 0x0001 | 0x0004)
            else:
                win.moveTo(int(x), int(y))
            done += 1
        except Exception as e:
            print(f"창 정렬 실패: {e}")
    print(f"창 정렬 완료: {done}개 창을 겹치지 않게 배치했습니다 (왼쪽부터 #1, #2, #3)")
    return done


def find_window():
    """마우스가 올라가 있는 거상 창을 우선, 없으면 첫 번째 창"""
    wins = find_windows()
    if not wins:
        return None
    try:
        mx, my = pyautogui.position()
        for w in wins:
            if w.left <= mx < w.left + w.width and w.top <= my < w.top + w.height:
                return w
    except Exception:
        pass
    return wins[0]


def _hwnd(win):
    """창의 HWND(창 핸들)를 돌려줍니다. 없으면 None. 두 창 모두 제목이 "Gersang"이라
    제목으로 찾으면 다른 창이 앞으로 올 수 있으므로, HWND로 직접 지정합니다."""
    if win is None:
        return None
    try:
        h = getattr(win, "_hWnd", None)
        return int(h) if h is not None else None
    except Exception:
        return None


def _foreground_hwnd():
    try:
        return int(ctypes.windll.user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


def _foreground_title():
    """지금 포그라운드인 창의 제목을 돌려줍니다 (진단용). 실패하면 빈 문자열."""
    try:
        u = ctypes.windll.user32
        hwnd = u.GetForegroundWindow()
        if not hwnd:
            return ""
        n = u.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value or ""
    except Exception:
        return ""


def _try_set_foreground(hwnd):
    """HWND 창을 포그라운드로 가져오기를 한 번 시도합니다. 성공하면 True.
    SetForegroundWindow -> BringWindowToTop -> SetFocus 순으로 부릅니다.
    Windows는 백그라운드 프로세스의 SetForegroundWindow를 거부할 수 있으므로
    (포그라운드 잠금), 실패하면 AttachThreadInput으로 현재 포그라운드 스레드에
    붙어서 다시 시도합니다."""
    u = ctypes.windll.user32
    try:
        if u.IsIconic(hwnd):  # 최소화된 창이면 먼저 복원
            u.ShowWindow(hwnd, 9)  # SW_RESTORE
    except Exception:
        pass
    try:
        u.SetForegroundWindow(hwnd)
        u.BringWindowToTop(hwnd)
        u.SetFocus(hwnd)
    except Exception:
        pass
    if _foreground_hwnd() == hwnd:
        return True
    # 포그라운드 잠금 우회: 현재 포그라운드 창의 스레드에 AttachThreadInput으로 붙인 뒤 재시도
    try:
        fg = u.GetForegroundWindow()
        fg_thread = u.GetWindowThreadProcessId(fg, None) if fg else 0
        my_thread = ctypes.windll.kernel32.GetCurrentThreadId()
        if fg_thread and my_thread:
            u.AttachThreadInput(fg_thread, my_thread, True)
            try:
                u.SetForegroundWindow(hwnd)
                u.BringWindowToTop(hwnd)
                u.SetFocus(hwnd)
            finally:
                u.AttachThreadInput(fg_thread, my_thread, False)
    except Exception:
        pass
    return _foreground_hwnd() == hwnd


def activate_window(win, retries=None, wait=None):
    """HWND로 지정한 창을 포그라운드로 가져옵니다. 성공하면 True.
    (v2.4) 예전에는 pygetwindow의 win.activate()를 쓰고 예외를 삼켰습니다.
    SetForegroundWindow가 거부되면(포그라운드 잠금) activate()는 조용히 실패하고,
    그 뒤 키 입력은 앞에 있던 창(#1이나 도우미 창)에 가버렸습니다. #2 게이지가
    안 찬 가장 유력한 원인입니다. 이제 매 시도 뒤 GetForegroundWindow()로
    실제로 앞에 왔는지 확인하고, 안 되면 재시도합니다. 끝까지 안 되면 False를
    돌려줘서, 호출자가 키를 보내지 않고 실패를 로그에 남기게 합니다."""
    hwnd = _hwnd(win)
    if hwnd is None:
        try:  # 핸들을 모르면 예전 방식이 최선입니다
            win.activate()
            time.sleep(0.25)
            return True
        except Exception:
            return False
    if _foreground_hwnd() == hwnd:
        return True
    tries = GAUGE_ACTIVATE_RETRIES if retries is None else retries
    pause = GAUGE_ACTIVATE_WAIT if wait is None else wait
    for _attempt in range(max(1, int(tries) + 1)):
        if _try_set_foreground(hwnd):
            return True
        time.sleep(pause)
    return _foreground_hwnd() == hwnd


def bring_to_front(win):
    """창이 맨 앞이 아니면 앞으로 가져옴 (여러 창을 번갈아 조작할 때 사용).
    (v2.4) 제목 기반 win.activate() 대신 HWND 기반 activate_window()를 씁니다.
    성공 여부를 bool로 돌려줍니다. 마우스 클릭은 절대 좌표라 앞에 없어도 되지만,
    키 입력은 포그라운드 창에만 가므로 호출자는 결과를 확인해야 합니다."""
    try:
        if _foreground_hwnd() == _hwnd(win):
            return True
        return activate_window(win)
    except Exception:
        return False


_tls = threading.local()


def grab(win):
    """창 영역을 캡처해서 (BGR 이미지, 창 left, 창 top) 반환.
    캡처 실패(창 사라짐/해상도 변경 등) 시 캡처 객체를 새로 만들어 1회 재시도."""
    if win.width <= 0 or win.height <= 0:
        raise ValueError(f"창 크기가 비정상입니다: {win.width}x{win.height}")
    region = {"left": int(win.left), "top": int(win.top),
              "width": int(win.width), "height": int(win.height)}
    last_err = None
    for attempt in range(2):
        try:
            sct = getattr(_tls, "sct", None)
            if sct is None:
                sct = mss.MSS() if hasattr(mss, "MSS") else mss.mss()
                _tls.sct = sct
            shot = np.array(sct.grab(region))
            if shot.size == 0:
                raise ValueError("캡처 결과가 비어 있습니다")
            return cv2.cvtColor(shot, cv2.COLOR_BGRA2BGR), win.left, win.top
        except Exception as e:
            last_err = e
            _tls.sct = None  # 다음 시도에서 캡처 객체 재생성
    raise last_err


def load_templates(target_name=None):
    os.makedirs(TEMPLATE_DIR, exist_ok=True)
    result = []
    for path in sorted(glob.glob(os.path.join(TEMPLATE_DIR, f"{target_name or TARGET_NAME}_*.png"))):
        img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if img is not None:
            result.append((os.path.basename(path), img))
    return result


_scaled_tpl_cache = {}  # (템플릿 id, 배율) -> 크기 바꾼 템플릿


def _scaled_template(tpl, scale):
    if abs(scale - 1.0) < 1e-6:
        return tpl
    key = (id(tpl), round(scale, 3))
    out = _scaled_tpl_cache.get(key)
    if out is None:
        if len(_scaled_tpl_cache) > 200:
            _scaled_tpl_cache.clear()
        th, tw = tpl.shape[:2]
        out = cv2.resize(tpl, (max(4, int(tw * scale)), max(4, int(th * scale))),
                         interpolation=cv2.INTER_LINEAR)
        _scaled_tpl_cache[key] = out
    return out


def find_monster(frame, templates, win=None, state=None):
    """ROI 안에서 몬스터 후보를 찾아 캐릭터 가까운 순으로 정렬한다.

    v3.8.0: 실화면(diag7 등 1030x797) 측정 결과, 기존 방식은 템플릿 6장 x
    배율 10개를 원본 해상도로 매칭해 한 번에 약 1초가 걸렸고 최고 점수도
    0.62에 그쳤다. 절반 해상도로 줄여 매칭하면 점수가 오히려 오르고
    (diag7 0.66, 실화면 템플릿 추가 시 후보 5개 0.68~1.0) 시간은 약
    0.11초로 준다. 그래서:
    1차: 창 너비에서 예상 배율을 계산해 그 주변 3개 배율만 절반 해상도로.
         실화면 템플릿(_real)은 1030px 창 기준 배율 1.0, 기존 영상
         템플릿은 같은 창에서 배율 1.2가 최적이었다.
    2차: 1차에서 못 찾으면 전체 배율을 절반 해상도로 넓게 탐색.
    기준(THRESHOLD)은 0.60으로 낮추되, 클릭 전 이름표 확인이 오클릭을 막는다.
    """
    if state is None:
        state = window_state(win)
    h, w = frame.shape[:2]
    x1, y1 = int(w * ROI_RATIO[0]), int(h * ROI_RATIO[1])
    x2, y2 = int(w * (1 - ROI_RATIO[2])), int(h * (1 - ROI_RATIO[3]))
    gray_full = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    factor = 0.5
    gray = cv2.resize(gray_full, None, fx=factor, fy=factor,
                      interpolation=cv2.INTER_AREA)
    pcx, pcy = w * float(PLAYER_CENTER_RATIO[0]), h * float(PLAYER_CENTER_RATIO[1])
    state["last_best_score"] = 0.0
    state["last_best_scale"] = None
    state["last_candidates"] = []

    def scan(scale_list_for):
        raw = []
        for name, tpl0 in templates:
            for scale in scale_list_for(name):
                tpl = _scaled_template(tpl0, scale * factor)
                th, tw = tpl.shape[:2]
                if gray.shape[0] < th or gray.shape[1] < tw:
                    continue
                res = cv2.matchTemplate(gray, tpl, cv2.TM_CCOEFF_NORMED)
                _, score, _, _loc = cv2.minMaxLoc(res)
                if score > state["last_best_score"]:
                    state["last_best_score"] = float(score)
                    state["last_best_scale"] = round(scale, 2)
                if score < THRESHOLD:
                    continue
                work = res.copy()
                for _ in range(4):
                    _, sc, _, loc = cv2.minMaxLoc(work)
                    if sc < THRESHOLD:
                        break
                    cx = int(x1 + (loc[0] + tw / 2) / factor)
                    cy = int(y1 + (loc[1] + th / 2) / factor)
                    # 좌측 초상화/우측 아이콘 UI 영역 후보 제외 (실화면 오탐 방지)
                    if 0.055 * w < cx < 0.94 * w:
                        bw, bh = int(tw / factor), int(th / factor)
                        raw.append((float(sc), cx, cy,
                                    (cx - bw // 2, cy - bh // 2, bw, bh), scale))
                    r = max(tw, th)
                    work[max(0, loc[1] - r):loc[1] + r + 1,
                         max(0, loc[0] - r):loc[0] + r + 1] = -1.0
        return raw

    def expected_scales(name):
        base = (w / 1030.0) if "_real" in str(name) else (1.2 * w / 1030.0)
        last = state.get("last_tpl_scale")
        mults = [0.92, 1.0, 1.08]
        if last:
            # 지난번 성공 배율이 예상 범위 안이면 그 배율을 먼저
            ratio = last / base if base else 1.0
            if 0.85 <= ratio <= 1.15:
                mults = [ratio] + [m for m in mults if abs(m - ratio) > 0.03]
        return [base * m for m in mults]

    raw = scan(expected_scales)
    if not raw:
        raw = scan(lambda name: list(TEMPLATE_SCALES) or [1.0])
    if not raw:
        return None
    raw.sort(key=lambda c: -c[0])
    kept = []
    dedupe_r = scaled_px(45, w)
    for cand in raw:
        if any(abs(cand[1] - k[1]) < dedupe_r and abs(cand[2] - k[2]) < dedupe_r
               for k in kept):
            continue
        kept.append(cand)
    cands = sorted((((c[1] - pcx) ** 2 + (c[2] - pcy) ** 2) ** 0.5,
                     c[1], c[2], c[3]) for c in kept)
    state["last_candidates"] = cands
    state["last_tpl_scale"] = kept[0][4]
    dist, cx, cy, box = cands[0]
    score = max(c[0] for c in kept if c[1] == cx and c[2] == cy)
    return (cx, cy, score, box)

def find_monster_color(frame, win=None, state=None):
    """흰색 계열 덩어리를 찾아 내 캐릭터(화면 중앙)에서 가장 가까운 것을 반환"""
    if state is None:
        state = window_state(win)
    h, w = frame.shape[:2]
    # 창 너비에 맞게 픽셀 기준값을 스케일합니다. (v2, 기준 1280px)
    _s = scale_factor(w)
    _blob_w = (scaled_px(BLOB_W[0], w), scaled_px(BLOB_W[1], w))
    _blob_h = (scaled_px(BLOB_H[0], w), scaled_px(BLOB_H[1], w))
    _player_r = scaled_px(PLAYER_EXCLUDE_R, w)
    _fire_margin = scaled_px(FIRE_MARGIN, w)
    x1, y1 = int(w * COLOR_ROI_RATIO[0]), int(h * COLOR_ROI_RATIO[1])
    x2, y2 = int(w * (1 - COLOR_ROI_RATIO[2])), int(h * (1 - COLOR_ROI_RATIO[3]))
    hsv = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (0, 0, COLOR_V_MIN), (179, COLOR_S_MAX, 255))

    for rx1, ry1, rx2, ry2 in EXCLUDE_RECTS:
        ex1, ey1 = int(w * rx1) - x1, int(h * ry1) - y1
        ex2, ey2 = int(w * rx2) - x1, int(h * ry2) - y1
        mask[max(0, ey1):max(0, ey2), max(0, ex1):max(0, ex2)] = 0

    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    pcx, pcy = w * float(PLAYER_CENTER_RATIO[0]), h * float(PLAYER_CENTER_RATIO[1])
    boxes, best, cands, burning = [], None, [], []
    # 굵은 주황/노랑 덩어리 = 불길. 얇은 글씨(이름표, 숫자)는 침식으로 지워서 제외
    fire = cv2.erode(cv2.inRange(hsv, FIRE_LOW, FIRE_HIGH), np.ones((3, 3), np.uint8)) if FIRE_SKIP else None
    for c in contours:
        bx, by, bw, bh = cv2.boundingRect(c)
        if not (_blob_w[0] <= bw <= _blob_w[1] and _blob_h[0] <= bh <= _blob_h[1]):
            continue
        if bw / bh > BLOB_MAX_RATIO:
            continue
        if cv2.contourArea(c) / (bw * bh) < BLOB_MIN_FILL:
            continue
        cx, cy = x1 + bx + bw // 2, y1 + by + bh // 2
        dist = ((cx - pcx) ** 2 + (cy - pcy) ** 2) ** 0.5
        if dist < _player_r:
            continue
        box = (x1 + bx, y1 + by, bw, bh)
        if FIRE_SKIP:
            fy1, fy2 = max(0, by - _fire_margin), by + bh + _fire_margin
            fx1, fx2 = max(0, bx - _fire_margin), bx + bw + _fire_margin
            if cv2.countNonZero(fire[fy1:fy2, fx1:fx2]) >= FIRE_MIN:
                burning.append(box)  # 불길에 싸인 몬스터는 후보에서 뺌
                continue
        boxes.append(box)
        cands.append((dist, cx, cy, box))
        if best is None or dist < best[0]:
            best = (dist, cx, cy, box)

    state["last_mask"], state["last_boxes"] = mask, boxes
    state["last_best_score"] = float(len(boxes))
    state["last_burning"] = burning
    state["last_candidates"] = sorted(cands)
    if best is None:
        return None
    return (best[1], best[2], 1.0, best[3])


def detect(frame, templates, win=None, state=None):
    if state is None:
        state = window_state(win)
    if MODE == "color":
        return find_monster_color(frame, win=win, state=state)
    if MODE == "color+template":
        # 석사자: 검증된 흰 덩어리 탐지를 먼저 쓰고, 못 찾으면 영상 템플릿으로 보조.
        # (전투 화면에서는 step()이 먼저 걸러내므로 템플릿 오탐이 클릭으로 이어지지 않음)
        found = find_monster_color(frame, win=win, state=state)
        if found:
            return found
        return find_monster(frame, templates, win=win, state=state)
    return find_monster(frame, templates, win=win, state=state)


def monster_engaged(frame, cx, cy):
    """이미 전투 중인 몬스터인지 (불길 이펙트). (v3.8.5 사용자 루틴)
    후보 주변에 굵은 주황/노랑 불길이 많으면 빠르게 넘깁니다."""
    if not FIRE_SKIP:
        return False
    h, w = frame.shape[:2]
    cx, cy = int(cx), int(cy)
    x1, x2 = max(0, cx - 55), min(w, cx + 55)
    y1, y2 = max(0, cy - 50), min(h, cy + 40)
    if x2 - x1 < 10 or y2 - y1 < 10:
        return False
    hsv = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    fire = cv2.erode(cv2.inRange(hsv, FIRE_LOW, FIRE_HIGH),
                     np.ones((3, 3), np.uint8))
    return int(cv2.countNonZero(fire)) >= int(FIRE_MIN) * 3


def frame_motion(prev_small, frame):
    """이전 축소 프레임과 비교한 화면 변화량. 캐릭터 이동 중인지 판단용."""
    small = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY),
                       (160, 120), interpolation=cv2.INTER_AREA)
    if prev_small is None:
        return 0.0, small
    return float(cv2.absdiff(prev_small, small).mean()), small


def click_target(win_left, win_top, cx, cy, win=None, before=None, state=None):
    """창 내부 상대 좌표 -> 모니터 절대 좌표로 바꾸고 우클릭"""
    if state is None:
        state = window_state(win)
    cx, cy = int(round(float(cx))), int(round(float(cy)))
    ax = int(win_left) + cx + random.randint(-int(CLICK_JITTER), int(CLICK_JITTER))
    ay = int(win_top) + cy + random.randint(-int(CLICK_JITTER), int(CLICK_JITTER))

    _win_w = getattr(win, "width", SCALE_REF_W) if win is not None else SCALE_REF_W
    _spot_r = scaled_px(SAME_SPOT_RADIUS, _win_w)
    lx, ly, lt = state["last_click"]
    if time.time() - lt < SAME_SPOT_COOLDOWN and abs(ax - lx) < _spot_r and abs(ay - ly) < _spot_r:
        return False

    smooth_move(ax, ay)
    time.sleep(random.uniform(*PRE_HOVER_DELAY))  # 게임이 마우스 위치를 인식할 시간
    px, py = pyautogui.position()
    if abs(px - ax) > 8 or abs(py - ay) > 8:
        print(f"마우스 이동 실패? 목표 ({ax}, {ay}) / 실제 ({px}, {py})")
    if HOVER_VERIFY and win is not None and before is not None:
        time.sleep(VERIFY_DELAY)
        after, _l, _t = grab(win)
        new_px = new_orange_count(before, after, cx, cy)
        if new_px < ORANGE_MIN:
            # 이름표가 늦게 뜨는 경우만 한 번 더 확인 (빠른 경우엔 대기 없음)
            time.sleep(0.04)
            after, _l, _t = grab(win)
            new_px = max(new_px, new_orange_count(before, after, cx, cy))
        if new_px < ORANGE_MIN:
            log_event("", f"이름표 없음 (새 주황 픽셀 {new_px}개 < {ORANGE_MIN}) -> 클릭 안 함")
            state["failed_spots"].append((ax, ay, time.time()))
            return False
    _send_mouse(MOUSEEVENTF_RIGHTDOWN)          # 누름과 뗌 사이에 간격을 줘야 게임이 클릭으로 인식
    time.sleep(random.uniform(*CLICK_HOLD))
    _send_mouse(MOUSEEVENTF_RIGHTUP)
    state["last_click"] = (ax, ay, time.time())
    return True


ORANGE_LOW, ORANGE_HIGH = (5, 120, 150), (25, 255, 255)  # 주황색 HSV 범위


def new_orange_count(before, after, cx, cy):
    """마우스를 올리기 전/후 비교해서 커서 주변에 새로 생긴 주황 픽셀 수를 반환"""
    h, w = after.shape[:2]
    cx, cy = int(round(float(cx))), int(round(float(cy)))
    x1 = max(0, cx + int(ORANGE_BOX[0])); y1 = max(0, cy + int(ORANGE_BOX[1]))
    x2 = min(w, cx + int(ORANGE_BOX[2])); y2 = min(h, cy + int(ORANGE_BOX[3]))
    if x2 <= x1 or y2 <= y1:
        return 0

    def mask(img):
        return cv2.inRange(cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV), ORANGE_LOW, ORANGE_HIGH)

    old = cv2.dilate(mask(before), np.ones((5, 5), np.uint8))  # 원래 있던 주황(풀, 꽃)은 제외
    return int(cv2.countNonZero(cv2.bitwise_and(mask(after), cv2.bitwise_not(old))))


def check_hover():
    """F5: 마우스를 몬스터 위에 올리고 누르면 이름표 주변을 hover_debug.png 로 저장"""
    win = find_window()
    if not win:
        print("[F5] 거상 창을 찾지 못했습니다.")
        return
    frame, left, top = grab(win)
    mx, my = pyautogui.position()
    cx, cy = mx - left, my - top
    h, w = frame.shape[:2]
    cx, cy = int(cx), int(cy)
    x1 = max(0, cx + int(ORANGE_BOX[0])); y1 = max(0, cy + int(ORANGE_BOX[1]))
    x2 = min(w, cx + int(ORANGE_BOX[2])); y2 = min(h, cy + int(ORANGE_BOX[3]))
    if x2 <= x1 or y2 <= y1:
        print("[F5] 마우스가 게임 창 밖에 있습니다.")
        return
    crop = frame[y1:y2, x1:x2]
    mask = cv2.inRange(cv2.cvtColor(crop, cv2.COLOR_BGR2HSV), ORANGE_LOW, ORANGE_HIGH)
    big = lambda im: cv2.resize(im, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
    out = np.hstack([big(crop), cv2.cvtColor(big(mask), cv2.COLOR_GRAY2BGR)])
    cv2.imencode(".png", out)[1].tofile("hover_debug.png")
    print(f"[F5] 주황 픽셀 {int(cv2.countNonZero(mask))}개 - hover_debug.png 저장 (왼쪽 원본 / 오른쪽 주황 마스크)")


def black_ratio(frame):
    """전투 화면 판단용: 지정 영역에서 거의 검은 픽셀이 차지하는 비율"""
    h, w = frame.shape[:2]
    x1, y1 = int(w * BATTLE_ROI_RATIO[0]), int(h * BATTLE_ROI_RATIO[1])
    x2, y2 = int(w * BATTLE_ROI_RATIO[2]), int(h * BATTLE_ROI_RATIO[3])
    roi = frame[y1:y2:4, x1:x2:4]
    if roi.size == 0:
        return 0.0
    return float((roi.max(axis=2) < BATTLE_BLACK_V).mean())


def alert_kind_from_name(name):
    """팝업 템플릿 파일명으로 종류를 구분합니다. (v3.7.5)
    검증 팝업은 마패 인증과 보안문자 등 2종류가 뜹니다. F4로 저장할 때
    종류별 버튼을 쓰면 파일명에 종류가 들어가고, 알림 문구에 그대로 나옵니다."""
    n = str(name).lower()
    if "마패" in n or "mapae" in n:
        return "마패 인증"
    if "보안문자" in n or "captcha" in n or "security" in n:
        return "보안문자"
    if "운영자" in n or "operator" in n:
        return "운영자 확인"
    return "검증 팝업"


def load_alert_templates():
    """alerts 폴더의 팝업 템플릿을 (파일명, 종류, 이미지)로 읽습니다.
    마패/보안문자 두 종류를 각각 F4로 저장해 두어야 둘 다 감지됩니다."""
    os.makedirs(ALERT_DIR, exist_ok=True)
    result = []
    for path in sorted(glob.glob(os.path.join(ALERT_DIR, "*.png"))):
        img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if img is not None:
            name = os.path.basename(path)
            result.append((name, alert_kind_from_name(name), img))
    return result


def detect_alert_kind(frame, templates):
    """팝업이 보이면 (종류, 유사도, 파일명), 없으면 None. (v3.7.5)
    다중 배율로 매칭해 창 크기가 달라도 감지합니다."""
    if not templates:
        return None
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    best = None
    for item in templates:
        if isinstance(item, tuple) and len(item) == 3:
            name, kind, tpl0 = item
        else:  # 옛 형식(이미지만) 호환
            name, kind, tpl0 = "", "검증 팝업", item
        for scale in (0.8, 0.9, 1.0, 1.1, 1.25):
            tpl = _scaled_template(tpl0, scale)
            if gray.shape[0] < tpl.shape[0] or gray.shape[1] < tpl.shape[1]:
                continue
            _, score, _, _ = cv2.minMaxLoc(
                cv2.matchTemplate(gray, tpl, cv2.TM_CCOEFF_NORMED))
            if score >= ALERT_THRESHOLD and (best is None or score > best[1]):
                best = (kind, float(score), name)
    return best


def detect_alert(frame, templates):
    """저장해 둔 팝업 이미지가 화면에 보이면 True"""
    return detect_alert_kind(frame, templates) is not None


def save_alert_template(kind="검증 팝업"):
    """F4: 팝업이 떠 있을 때 마우스를 팝업 문구 가운데에 두고 누르면 이미지로 저장.
    종류(마패 인증/보안문자)를 파일명에 넣어 알림에서 구분합니다."""
    win = find_window()
    if not win:
        print("[F4] 거상 창을 찾지 못했습니다.")
        return
    frame, left, top = grab(win)
    mx, my = pyautogui.position()
    cx, cy = mx - left, my - top
    x1, y1 = max(0, int(cx) - int(ALERT_W) // 2), max(0, int(cy) - int(ALERT_H) // 2)
    crop = frame[y1:y1 + int(ALERT_H), x1:x1 + int(ALERT_W)]
    if crop.size == 0:
        print("[F4] 마우스가 게임 창 밖에 있습니다.")
        return
    os.makedirs(ALERT_DIR, exist_ok=True)
    path = os.path.join(ALERT_DIR, f"popup_{kind}_{int(time.time())}.png")
    cv2.imencode(".png", crop)[1].tofile(path)
    print(f"[F4] {kind} 팝업 이미지 저장: {path}")


def load_item_templates():
    os.makedirs(ITEM_DIR, exist_ok=True)
    result = []
    for path in glob.glob(os.path.join(ITEM_DIR, "*.png")):
        img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if img is not None:
            result.append(img)
    return result


_item_scaled_cache = {}       # (템플릿 목록 id, 창 너비) -> 창 크기에 맞게 크기 바꾼 템플릿 목록
_last_item_debug = 0.0         # 근접 실패 진단(item_debug.png) 마지막 저장 시각 (10초에 1번만)


def _scaled_item_templates(templates, width):
    """아이콘 템플릿을 현재 창 너비에 맞게 크기 바꿉니다. (v2.3)
    템플릿은 40x40으로 저장된 크기 그대로인데, 창이 크거나 작으면 화면 속 아이콘도
    커지거나 작아져서 그대로는 유사도가 떨어집니다. 창 너비 기준(1280px = 1.0)으로
    스케일합니다. 같은 창 크기·같은 템플릿 목록이면 바꾼 결과를 재사용합니다."""
    key = (id(templates), int(width))
    cached = _item_scaled_cache.get(key)
    if cached is not None:
        return cached
    _item_scaled_cache.clear()
    scale = scale_factor(width)
    scaled = []
    for tpl in templates:
        if abs(scale - 1.0) < 0.01:
            scaled.append(tpl)
            continue
        nw = max(1, int(round(tpl.shape[1] * scale)))
        nh = max(1, int(round(tpl.shape[0] * scale)))
        interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
        scaled.append(cv2.resize(tpl, (nw, nh), interpolation=interp))
    _item_scaled_cache[key] = scaled
    return scaled


def detect_item(frame, templates, win=None):
    """전투 화면 상단 중앙부에 뜨는 선조의 영혼석(조선) 아이콘을 찾습니다.
    (찾음, 최고 유사도, 가장 잘 맞는 위치) 반환. 위치는 화면 속 가장 잘 맞는 곳의
    왼쪽 위 좌표 (x, y)이고, 못 찾으면 None입니다.
    (v2.3: 예전에는 True/False만 돌려줬습니다. 이제 최고 유사도와 위치도 함께
    돌려줘서, 아슬아슬하게 못 찾은 경우를 진단할 수 있습니다. 템플릿은 창 크기에
    맞게 스케일합니다. 매칭은 전체 화면이 아니라 ITEM_ROI_RATIO 영역(전투 화면
    상단 중앙부, 가로 30~70%·세로 0~30%) 안에서만 합니다. 획득창이 아니라 전투
    화면 상단 중앙이 감지 대상입니다. 전체 화면을 보면 필드·채팅의 비슷한 파란
    아이콘이 오인식을 일으키고, 매칭 범위도 넓어져 느려집니다.)
    근접 실패(최고 유사도가 ITEM_DEBUG_LOW 이상이고 ITEM_THRESHOLD 미만)이면
    10초에 1번만 noritool.log에 최고 유사도를 남기고, ROI 박스(초록)와 가장 잘
    맞는 곳(빨강)을 표시한 item_debug.png를 저장합니다. 템플릿이 없으면
    (False, 0.0, None)입니다."""
    global _last_item_debug
    if not templates:
        return False, 0.0, None
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    # 상단 중앙 ROI만 잘라서 매칭합니다. (v2.3: 전체 화면 -> 상단 중앙 ROI)
    rx1, ry1 = int(w * ITEM_ROI_RATIO[0]), int(h * ITEM_ROI_RATIO[1])
    rx2, ry2 = int(w * (1 - ITEM_ROI_RATIO[2])), int(h * (1 - ITEM_ROI_RATIO[3]))
    roi = gray[ry1:ry2, rx1:rx2]
    if roi.size == 0:
        return False, 0.0, None
    scaled = _scaled_item_templates(templates, w)
    best_score = 0.0
    best_loc = None
    best_size = (0, 0)
    for tpl in scaled:
        th, tw = tpl.shape[:2]
        if roi.shape[0] < th or roi.shape[1] < tw:
            continue
        _, score, _, loc = cv2.minMaxLoc(cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED))
        if score > best_score:
            best_score = float(score)
            best_loc = (rx1 + int(loc[0]), ry1 + int(loc[1]))  # ROI 안 좌표 -> 화면 절대 좌표
            best_size = (tw, th)
    found = best_score >= ITEM_THRESHOLD
    if not found and ITEM_DEBUG_LOW <= best_score < ITEM_THRESHOLD:
        now = time.time()
        if now - _last_item_debug >= 10.0:  # 10초에 1번만 (매 사이클마다 남기면 로그가 넘침)
            _last_item_debug = now
            log_event("", f"영혼석 아슬아슬: 최고 유사도 {best_score:.2f} (기준 {ITEM_THRESHOLD}) "
                          f"-> 템플릿이 안 맞거나 전투 화면 상단 중앙 아이콘이 짧게 떴을 수 있습니다. item_debug.png 저장")
            if best_loc is not None:
                dbg = frame.copy()
                # 초록 박스 = 매칭한 상단 중앙 ROI, 빨간 박스 = 가장 잘 맞는 곳
                cv2.rectangle(dbg, (rx1, ry1), (rx2, ry2), (0, 255, 0), 1)
                cv2.rectangle(dbg, best_loc,
                              (best_loc[0] + best_size[0], best_loc[1] + best_size[1]),
                              (0, 0, 255), 2)
                try:
                    cv2.imencode(".png", dbg)[1].tofile(
                        os.path.join(BASE_DIR, "item_debug.png"))
                except Exception:
                    pass
    return found, best_score, best_loc


def detect_item_bool(frame, templates, win=None):
    """detect_item의 True/False만 필요한 곳을 위한 호환용 래퍼."""
    found, _score, _loc = detect_item(frame, templates, win=win)
    return found


def save_item_template():
    """F3: 영혼석 아이콘을 저장합니다. 전투 화면 상단 중앙에 아이콘이 떠 있을 때
    마우스를 그 아이콘 한가운데에 두고 누르면 가장 정확합니다.
    인벤토리의 파란 수정 아이콘("선조의 영혼석(조선)")에 두고 저장해도 되지만,
    그건 생김새 참고용입니다. 전투 화면 아이콘과 크기·배경이 다르면 유사도가
    떨어지므로, 가능하면 전투 화면 상단 중앙 아이콘으로 저장하세요."""
    win = find_window()
    if not win:
        print("[F3] 거상 창을 찾지 못했습니다.")
        return
    frame, left, top = grab(win)
    mx, my = pyautogui.position()
    cx, cy = mx - left, my - top
    x1, y1 = max(0, int(cx) - int(ITEM_W) // 2), max(0, int(cy) - int(ITEM_H) // 2)
    crop = frame[y1:y1 + int(ITEM_H), x1:x1 + int(ITEM_W)]
    if crop.size == 0:
        print("[F3] 마우스가 게임 창 밖에 있습니다.")
        return
    os.makedirs(ITEM_DIR, exist_ok=True)
    path = os.path.join(ITEM_DIR, f"soul_{int(time.time())}.png")
    cv2.imencode(".png", crop)[1].tofile(path)
    print(f"[F3] 영혼석 아이콘 저장: {path}")


def key_down(*vks):
    """윈도우 API 로 키가 눌려 있는지 직접 확인 (keyboard 패키지 후킹과 무관)"""
    return any(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000 for vk in vks)


def gauge_green_count(frame):
    """게이지 영역의 초록 픽셀 수와 영역 좌표를 반환"""
    h, w = frame.shape[:2]
    x1, y1 = int(w * GAUGE_ROI_RATIO[0]), int(h * GAUGE_ROI_RATIO[1])
    x2, y2 = int(w * GAUGE_ROI_RATIO[2]), int(h * GAUGE_ROI_RATIO[3])
    roi = frame[y1:y2, x1:x2]
    if roi.size == 0:
        return 0, (x1, y1, x2, y2)
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, GAUGE_HSV_LOW, GAUGE_HSV_HIGH)
    # v3.7.7: HSV 경계에서 놓치는 어두운 초록도 잡도록 G 우세 픽셀을 합친다.
    b, g, r = cv2.split(roi.astype("int16"))
    green_dom = ((g > r + 25) & (g > b + 15) & (g > 70)).astype("uint8") * 255
    mask = cv2.bitwise_or(mask, green_dom)
    return int(cv2.countNonZero(mask)), (x1, y1, x2, y2)


def gauge_low_threshold(frame):
    """화면 크기에 맞춘 포만감 10% 선제 보충 기준 픽셀 수를 반환합니다."""
    h, w = frame.shape[:2]
    scale = (float(w) / 1024.0) * (float(h) / 768.0)
    return max(int(GAUGE_GREEN_MIN), int(round(float(GAUGE_LOW_THRESHOLD_PX) * scale)))

def is_battle_frame(frame, in_battle=False, pending=False):
    """전투 화면 판정 (v3.8.6 히스테리시스, v4.0.4 진입 보조).
    진입: 검정 비율 >= BATTLE_BLACK_RATIO. 단 우클릭 후 진입 대기 중에는
    검정이 유지 하한(18%) 이상이고 필드 게이지가 사라졌으면 전투로 본다.
    diag14 전투 화면 검정 22%로 25% 기준만으로는 진입을 놓쳤고, diag18
    필드는 10%였다. 대기 중이 아닐 때는 기존 기준을 유지해 필드 오탐을 막는다.
    유지: 전투 중에는 검정이 유지 하한 이상이고 게이지가 안 보이면 전투다."""
    ratio = black_ratio(frame)
    if ratio >= float(BATTLE_BLACK_RATIO):
        return True
    if (in_battle or pending) and ratio >= float(
            BATTLE_BLACK_EXIT_RATIO if in_battle
            else BATTLE_ENTRY_PENDING_BLACK_RATIO):
        try:
            count, _roi = gauge_green_count(frame)
        except Exception:
            count = 0
        return count < int(GAUGE_GREEN_MIN)
    return False


def battle_evidence(frame, in_battle=False, judge=None, hp_result=None):
    """v4.0.2 진입/유지/종료 판정 근거를 한곳에서 계산한다.
    반환 dict: black, gauge, minimap_px/clusters, hp_bars, entry, maintain, field."""
    ratio = black_ratio(frame)
    try:
        gauge, _roi = gauge_green_count(frame)
    except Exception:
        gauge = 0
    judge = judge or {}
    hp_bars = len((hp_result or {}).get("bars") or [])
    entry = ratio >= float(BATTLE_BLACK_RATIO)
    maintain = bool(entry or (in_battle and ratio >= float(BATTLE_BLACK_EXIT_RATIO)
                              and gauge < int(GAUGE_GREEN_MIN))
                    or (in_battle and judge.get("viewport")
                        and (judge.get("clusters") or hp_bars)))
    return {"black": ratio, "gauge": int(gauge),
            "minimap_px": int(judge.get("enemy_px", 0) or 0),
            "minimap_clusters": len(judge.get("clusters") or []),
            "hp_bars": hp_bars, "entry": bool(entry),
            "maintain": maintain, "field": bool(not maintain
                                                and gauge >= int(GAUGE_GREEN_MIN))}


def stable_unit_count(st, units):
    """v4.0.2 HP바 부대 수가 프레임마다 흔들릴 때 연속 확인 후 변경."""
    units = int(units or 0)
    prev = st.get("battle_units_candidate")
    if prev is None or int(prev) == units:
        st["battle_units_candidate"] = units
        st["battle_units_candidate_hits"] = int(st.get("battle_units_candidate_hits", 0)) + 1
        return units
    if st.get("battle_units_pending") == units:
        st["battle_units_pending_hits"] = int(st.get("battle_units_pending_hits", 0)) + 1
    else:
        st["battle_units_pending"] = units
        st["battle_units_pending_hits"] = 1
    if st["battle_units_pending_hits"] >= max(1, int(HP_TARGET_CONFIRM_FRAMES)):
        st["battle_units_candidate"] = units
        st["battle_units_pending"] = None
        st["battle_units_pending_hits"] = 0
        return units
    return int(prev)


def press_gauge_keys(win, gui_hwnd=None):
    """게임 창을 앞으로 가져온 뒤 GAUGE_KEYS 조합을 GAUGE_PRESS_COUNT 번 누름.
    기본 방법(GAUGE_KEY_METHOD, 기본 "scancode")으로 먼저 누르고, 한 번이라도
    실패하면 그 누름만 스캔 코드 -> VK -> keyboard 패키지 -> pyautogui 순으로
    대신 누릅니다. 이미 시도한 방법은 건너뜁니다.
    성공한 방법과 횟수를 dict로 반환합니다:
    {"activated": bool, "scancode": n, "vk": n, "keyboard": n, "pyautogui": n,
     "failed": n, "sendinput": n, "foreground_before": str, "foreground_after": str,
     "foreground_lost": bool, "lost_to": str, "filled_after": bool, "green_after": n}
    ("sendinput"은 스캔 코드+VK 합계, 예전 로그와 호환용)
    (v2.6) v2.4는 누르기 전에 한 번만 포그라운드를 확인했습니다. 그런데 10번을
    누르는 데 약 2.3초가 걸리고, 그 사이에 다른 거상 창(전투 시작 등)이 앞으로
    튀어나오면 나머지 키가 엉뚱한 창에 갑니다. 이제 매번 누르기 전에 포그라운드를
    다시 확인하고, 바뀌었으면 `_try_set_foreground`로 한 번 되찾아보고, 그래도
    안 되면 거기서 멈추고 몇 번을 보냈는지 + 어느 창이 가로챘는지 로그에 남깁니다.
    잘못된 창에 키를 보내는 일은 없습니다.
    (v2.6) 누른 뒤에는 게이지가 실제로 찼는지 다시 캡처해 확인합니다.
    `GAUGE_VERIFY_AFTER_PRESS`가 켜져 있으면 0.5초 뒤 다시 찍어 초록 픽셀을 세고
    "찼습니다/아직 비어 있습니다"를 로그에 남깁니다. "눌렀으니 확인하세요"가 아니라
    프로그램이 직접 확인하는 것입니다.
    (v2.4) 가장 중요한 변경: 키를 누르기 전에 HWND 기반 activate_window()로
    해당 창이 실제로 포그라운드인지 확인합니다. 활성화에 실패하면 키를
    보내지 않고 {"activated": False, "failed": 10}을 돌려줍니다. 예전 코드는
    win.activate() 예외를 삼키고 그냥 눌렀기 때문에, #2 창이 앞에 오지 못한
    채로 #1이나 도우미 창에 alt+1이 가고 "게이지 채우는 중" 로그만 남았습니다.
    gui_hwnd를 주면, 도우미 창이 포그라운드였는지 로그에 남깁니다.
    (v2.2: 스캔 코드가 기본입니다. 직접 alt+1을 누르면 게이지가 차는데 프로그램이
    누르면 안 찼는데, 게임이 DirectInput으로 스캔 코드를 읽기 때문입니다.
    누름 시간 GAUGE_PRESS_HOLD=0.08초, 간격 GAUGE_PRESS_GAP=0.15초.
    창 활성화는 10번을 누르기 전에 한 번만 하고, 누르는 동안에는 다른 창이
    앞으로 오지 않습니다 (이 함수가 끝날 때까지 동기식으로 실행됩니다).
    주의: SendInput이 성공했다고 해서 게임이 입력을 받아들였다는 뜻은 아닙니다.
    게이지가 실제로 차는지로 확인해야 합니다. 모든 방법이 실패하면 경고를 남깁니다.)"""
    fg_before = _foreground_title()
    hwnd = _hwnd(win)
    result = {"activated": False, "scancode": 0, "vk": 0, "keyboard": 0,
              "pyautogui": 0, "failed": GAUGE_PRESS_COUNT,
              "foreground_before": fg_before, "foreground_after": fg_before,
              "foreground_lost": False, "lost_to": "",
              "filled_after": False, "green_after": 0, "battle_aborted": False, "battle_sent": 0}
    if gui_hwnd is not None and _foreground_hwnd() == int(gui_hwnd):
        log_event("", "도우미 창이 포그라운드였습니다 — 게임 창으로 전환합니다")
    activated = activate_window(win)
    result["activated"] = bool(activated)
    result["foreground_after"] = _foreground_title()
    if not activated:
        # 키를 보내지 않습니다. 잘못된 창에 alt+1이 가는 것보다 안 보내는 게 낫습니다.
        log_event("", f"창 활성화 실패, 키를 보내지 않음 (HWND 0x{_hwnd(win) or 0:X}, "
                      f"현재 포그라운드: '{result['foreground_after'] or '알 수 없음'}'). "
                      f"포그라운드 잠금일 수 있습니다. 도우미 창을 클릭한 직후나 "
                      f"다른 창을 만진 직후에 자주 생깁니다.", level="warning")
        return result
    time.sleep(0.25)  # 활성화 직후 바로 키가 가는 것을 방지
    result["failed"] = 0
    primary = (GAUGE_KEY_METHOD or "scancode").strip().lower()
    if primary not in _KEY_METHODS:
        primary = "scancode"
    fallbacks = [m for m in ("scancode", "vk", "keyboard", "pyautogui") if m != primary]
    sent = 0
    for _ in range(GAUGE_PRESS_COUNT):
        # (v2.7) 매번 누르기 전에 전투 화면인지도 확인합니다. 10번을 누르는 데
        # 약 2.3초가 걸리는데, 그 사이에 전투가 시작되면 나머지 키가 전투 화면에
        # 갑니다. 검정 비율이 기준 이상이면 거기서 멈춥니다.
        try:
            _bframe, _bl, _bt = grab(win)
            if is_battle_frame(_bframe, True):
                result["battle_aborted"] = True
                result["battle_sent"] = sent
                log_event("", f"전투 시작 감지, 게이지 채움 중단 ({sent}회 보낸 뒤)",
                          level="warning")
                break
        except Exception:
            pass
        # (v2.6) 매번 누르기 전에 이 창이 아직 포그라운드인지 확인합니다. 10번을
        # 누르는 동안 다른 거상 창이 앞으로 튀어나오면, 나머지 키가 그 창에 가버립니다.
        # 바뀌었으면 한 번 되찾아보고, 그래도 안 되면 거기서 멈춥니다.
        if hwnd is not None and _foreground_hwnd() != hwnd:
            if not _try_set_foreground(hwnd) or _foreground_hwnd() != hwnd:
                result["foreground_lost"] = True
                result["lost_to"] = _foreground_title()
                log_event("", f"게이지 채움 중단: {sent}회 보낸 뒤 다른 창"
                              f"('{result['lost_to'] or '알 수 없음'}')이 앞으로 와서 "
                              f"나머지 키를 보내지 않았습니다. 다음 주기에 다시 시도합니다.",
                          level="warning")
                break
        done_method = None
        if send_key_combo(GAUGE_KEYS, hold=GAUGE_PRESS_HOLD, method=primary):
            done_method = primary
        else:
            for method in fallbacks:
                if send_key_combo(GAUGE_KEYS, hold=GAUGE_PRESS_HOLD, method=method):
                    done_method = method
                    break
        if done_method:
            result[done_method] += 1
            sent += 1
        else:
            result["failed"] += 1
        time.sleep(GAUGE_PRESS_GAP)
    result["foreground_after"] = _foreground_title()
    total = GAUGE_PRESS_COUNT
    result["sendinput"] = result["scancode"] + result["vk"]
    log_event("", f"게이지 키 입력 결과 (방법 {primary} 우선, 창 활성화됨): 스캔 코드 {result['scancode']}/{total}회, "
                  f"VK {result['vk']}/{total}회, keyboard {result['keyboard']}/{total}회, "
                  f"pyautogui {result['pyautogui']}/{total}회, 실패 {result['failed']}/{total}회")
    if result["failed"] == total:
        log_event("", "게이지 키 입력이 모든 방법으로 실패했습니다. 관리자 권한으로 실행했는지 "
                      "확인하세요 (start_gersang_gui.vbs). 관리자 권한이 아닌 프로세스는 "
                      "관리자 권한으로 켠 게임에 입력을 보낼 수 없습니다 (UIPI).", level="warning")
    # (v2.6) 누른 뒤 게이지가 실제로 찼는지 다시 캡처해 확인합니다. mss 캡처는
    # 창이 포그라운드가 아니어도 되므로, 누르는 도중 포그라운드를 빼앗겼어도 확인은 됩니다.
    if GAUGE_VERIFY_AFTER_PRESS and sent > 0:
        try:
            time.sleep(GAUGE_VERIFY_WAIT)
            _frame, _l, _t = grab(win)
            green, _roi = gauge_green_count(_frame)
            result["green_after"] = green
            _fill_min = gauge_low_threshold(_frame)
            result["filled_after"] = green > _fill_min
            log_event("", f"게이지 채움 확인: 초록 {green}개 (유지 기준 {_fill_min}) -> "
                          f"{'찼습니다' if result['filled_after'] else '아직 비어 있습니다'}",
                      level="info" if result["filled_after"] else "warning")
        except Exception as _e:
            log_event("", f"게이지 채움 확인을 못 했습니다: {_e}", level="warning")
    return result


def press_battle_keys(win):
    """v2.8: 전투에 들어가면 BATTLE_ENTRY_KEYS("1", "h")를 순서대로 누릅니다.
    창을 앞으로 가져온 뒤 1을 누르고 BATTLE_ENTRY_DELAY 뒤 h를 누릅니다.
    스캔 코드 입력(GAUGE_KEY_METHOD)을 그대로 씁니다."""
    keys = tuple(BATTLE_ENTRY_KEYS or ("1", "h"))
    if not activate_window(win):
        log_event("", "전투 진입 키를 보내지 않았습니다: 창 활성화 실패", level="warning")
        return False
    time.sleep(0.25)
    ok = True
    for i, key in enumerate(keys):
        if i > 0:
            time.sleep(BATTLE_ENTRY_DELAY)
        _ok, _m = send_battle_key(key)
        if _ok:
            log_event("", f"전투 진입 키 '{key}' 입력 (방식 {_m})")
        else:
            log_event("", f"전투 진입 키 '{key}' 입력 실패", level="warning")
            ok = False
    return ok



def judge_minimap_units(frame):
    """전투화면 좌측 하단 미니맵(마름모 지도)의 상대 점 무리 개수로 부대 수를 판정합니다. (v3.0)

    한 부대는 점 10개 안팎이 무리(cluster)를 이룹니다. 점 개수가 아니라 무리 개수를 셉니다.
    아군 무리 제외 방법: 색 구분입니다. 아군 청록색(MINIMAP_ALLY_COLORS)에 더 가까운
    픽셀은 상대 점에서 제외합니다. 상대 점 색은 MINIMAP_ENEMY_COLORS(노란색/어두운
    파란색/흰색), 허용 오차는 MINIMAP_COLOR_TOL입니다.
    미니맵 영역은 MINIMAP_ROI_RATIO(창 비율 왼쪽/위/오른쪽/아래)이고, 그 안에서도
    마름모 안쪽만 봅니다 (모서리의 금색 프레임이 노란 점으로 오인되는 것을 막습니다).
    흰 사각형(현재 화면 표시) 테두리처럼 너무 큰 무리는 크기 상한으로 버립니다.
    반환: {"units": 부대 수, "enemy_px": 상대 점 픽셀 수, "ally_px": 아군 점 픽셀 수,
           "clusters": [(중심x, 중심y, 픽셀수), ...] (미니맵 영역 안 좌표),
           "raw_clusters": 크기 필터 전 무리 수, "roi": (x1, y1, x2, y2),
           "viewport": 흰 사각형(현재 화면 범위) bbox (미니맵 영역 안 좌표) 또는 None,
           "ally_center": 아군 점 중심 (미니맵 영역 안 좌표) 또는 None}
    units가 0이면 판정 실패입니다. 호출자가 4부대 이상 순서로 폴백합니다.
    numpy만으로 계산합니다 (OpenCV 없이도 단위 테스트할 수 있게)."""
    h, w = frame.shape[:2]
    x1 = max(0, int(w * MINIMAP_ROI_RATIO[0]))
    y1 = max(0, int(h * MINIMAP_ROI_RATIO[1]))
    x2 = min(w, int(w * MINIMAP_ROI_RATIO[2]))
    y2 = min(h, int(h * MINIMAP_ROI_RATIO[3]))
    result = {"units": 0, "enemy_px": 0, "ally_px": 0, "clusters": [],
              "raw_clusters": 0, "roi": (x1, y1, x2, y2),
              "viewport": None, "ally_center": None,
              "mode": "black", "reliable": True}
    if x2 - x1 < 10 or y2 - y1 < 10:
        return result
    crop = frame[y1:y2, x1:x2]
    rh, rw = crop.shape[:2]
    rgb = crop[:, :, ::-1].astype(np.int32)  # 캡처는 BGR, 설정 색은 RGB

    def _min_dist(colors):
        dist = None
        for color in colors or []:
            d = np.sqrt(((rgb - np.array(color, dtype=np.int32)) ** 2).sum(axis=2))
            dist = d if dist is None else np.minimum(dist, d)
        if dist is None:
            return np.full((rh, rw), 1e9)
        return dist

    d_enemy = _min_dist(MINIMAP_ENEMY_COLORS)
    d_ally = _min_dist(MINIMAP_ALLY_COLORS)
    # 마름모 안쪽만: 중심에서 가로/세로 반지름으로 정규화한 거리의 합이 0.92 이하
    yy, xx = np.mgrid[0:rh, 0:rw]
    # v3.7.5: 마름모 마스크를 느슨하게. 실전투 화면에서 상대 무리가 마름모
    # 오른쪽 아래 가장자리에 붙어 있어 0.97 기준으로는 무리 전체가 잘려 나갔습니다
    # (상대 점 0px의 원인 중 하나). 점 색이 뚜렷해 프레임 오인은 색으로 거릅니다.
    # v3.7.6: 실제 마름모 기하로 마스크. 패널 ROI 안에서 마름모는 중심
    # (0.50, 0.50), 반지름 (0.43, 0.36) 비율입니다 (diag4 실측). 예전
    # 느슨한 마스크는 위쪽 금색 프레임/UI까지 포함했습니다.
    diamond = (np.abs(xx - rw * 0.50) / (rw * 0.43)
               + np.abs(yy - rh * 0.50) / (rh * 0.36)) <= 1.08
    # 실측 점 색 규칙: 상대=노란색(199,171,84), 아군=파란색(56,72,104).
    # 색 거리만으로는 지형 붉은 무늬와 섞일 수 있어 규칙을 함께 씁니다.
    _r, _g, _b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    # 검정 미니맵 상대 점은 어두운 올리브 노란색 (135,116,20)입니다.
    # diag21:35의 실제 적 점은 RGB(108,92,20). 기존 R>=110에서 빠져
    # 미니맵 무리 0개가 되고 가장자리 HP바 오검출로 대체됐습니다.
    # 붉은 지형은 G-B 조건과 이후 군집 모양/밀도 필터로 분리합니다.
    yellow_dot = ((_r >= 95) & (_g >= 85) & (_b <= 80)
                  & (_r - _b >= 65) & (_g - _b >= 50))
    blue_dot = ((_b >= 75) & (_b <= 140) & (_b - _r >= 25) & (_r <= 95) & (_g >= 45) & (_g <= 135))
    # v3.8.3: 흰 사각형(뷰포트) 테두리는 세로선이 순백, 가로선이 회색
    # (약 183,183,183)이라 흰색 거리 45 기준으로는 가로선을 놓쳤고, 사각형이
    # 마름모 가장자리에 붙으면 세로선 한쪽이 마름모 밖으로 잘려 bbox가
    # 무너져 viewport=None -> 다이아몬드 기준 변환으로 오른쪽 빈 곳을
    # 가리켰습니다 (diag10: 목표 (0.74,0.57), 실제 몬스터는 중앙).
    # 그래서 밝은 중성색(채널 차 작음) 직선을 마름모 제한 없이 찾아
    # 뷰포트로 쓰고, 그 픽셀은 상대 점에서 제외합니다 (사각형 모서리가
    # 가짜 부대로 세어지던 문제도 함께 해결).
    _chan_max = rgb.max(axis=2)
    _chan_min = rgb.min(axis=2)
    neutral_bright = (_chan_min >= 150) & ((_chan_max - _chan_min) <= 25)
    line_min = max(8, int(round(float(MINIMAP_LINE_MIN) * (w / 1024.0))))
    line_mask = np.zeros_like(neutral_bright)
    for axis in (1, 0):  # 가로줄, 세로줄
        m = neutral_bright if axis == 1 else neutral_bright.T
        out = np.zeros_like(m)
        for i in range(m.shape[0]):
            row = m[i]
            if not row.any():
                continue
            edges = np.flatnonzero(np.diff(np.concatenate(([0], row.view(np.int8), [0]))))
            for st_, en_ in zip(edges[0::2], edges[1::2]):
                if en_ - st_ >= line_min:
                    out[i, st_:en_] = True
        line_mask |= out if axis == 1 else out.T
    # v3.9.9: 선 전체의 bbox를 쓰면 ROI 위쪽 HP 바 흰 구간까지 포함돼
    # 뷰포트가 깨졌습니다 (diag16: 실제 사각형 x112~177,y31~76인데
    # 전체 bbox 너비 초과로 None). 가로선 쌍과 세로선 쌍이 모서리에서
    # 만나는 직사각형만 후보로 삼아 가장 그럴듯한 것을 고릅니다.
    def _segments(mask, horizontal):
        segs = []
        m = mask if horizontal else mask.T
        for i in range(m.shape[0]):
            row = m[i]
            if not row.any():
                continue
            edges = np.flatnonzero(np.diff(
                np.concatenate(([0], row.view(np.int8), [0]))))
            for a, b in zip(edges[0::2], edges[1::2]):
                if b - a >= line_min:
                    segs.append((i, int(a), int(b - 1)))
        return segs

    _hsegs = _segments(line_mask, True)
    _vsegs = _segments(line_mask, False)
    _best_vp, _best_score = None, -1.0
    for _hy1, _hx1, _hx2 in _hsegs:
        for _hy2, _hx3, _hx4 in _hsegs:
            if _hy2 <= _hy1:
                continue
            _vx1, _vx2 = max(_hx1, _hx3), min(_hx2, _hx4)
            _vw, _vh = _vx2 - _vx1, _hy2 - _hy1
            if not (rw * 0.15 <= _vw <= rw * 0.55
                    and rh * 0.20 <= _vh <= rh * 0.65):
                continue
            # 좌우 세로선이 두 가로선 사이를 잇는지 확인
            def _side_ok(vx):
                for _dx in (-2, -1, 0, 1, 2):
                    _x = vx + _dx
                    if 0 <= _x < rw:
                        _col = line_mask[_hy1:_hy2 + 1, _x]
                        if _col.size and float(_col.mean()) >= 0.65:
                            return True
                return False
            _left, _right = _side_ok(_vx1), _side_ok(_vx2)
            if not (_left and _right):
                continue
            _score = _vw * _vh
            if _score > _best_score:
                _best_score = _score
                _best_vp = (_vx1, _hy1, _vx2, _hy2)
    if _best_vp is not None:
        result["viewport"] = _best_vp
    elif line_mask.any():
        # 직사각형 쌍을 못 찾으면 예전 전체 bbox 방식 폴백
        lys, lxs = np.nonzero(line_mask)
        vx1, vx2 = int(lxs.min()), int(lxs.max())
        vy1, vy2 = int(lys.min()), int(lys.max())
        if (rw * 0.15 <= vx2 - vx1 <= rw * 0.55
                and rh * 0.20 <= vy2 - vy1 <= rh * 0.65):
            result["viewport"] = (vx1, vy1, vx2, vy2)
    # 갈색/적갈색 점은 패널 배경(85,79,72)과 색 거리가 가까워, 채도
    # (채널 차)가 뚜렷한 픽셀만 점으로 봅니다. 마름모 꼭짓점의 금색
    # 프레임 장식도 제외합니다 (diag10 상단 프레임 오탐).
    saturated = (_chan_max - _chan_min) >= 35
    inside_frame = ((yy >= rh * 0.20) & (xx >= rw * 0.07)
                    & (xx <= rw * 0.93))
    # v3.9.9 배경 모드 실측: 검정 배경 diag들은 마름모 안 붉은 지형
    # 비율 0~4%, 지형 표시 diag16은 47%였습니다. 지형 모드에서는
    # 갈색/적갈색 점 기준색이 지형 전체와 겹쳐 상대 점 5,021px가
    # 됐으므로 그 색들을 빼고 밝은 점만 봅니다. 검정 모드에서는
    # 갈색 점이 실제 부대라 그대로 유지합니다.
    _diamond_px = max(1, int((diamond & inside_frame).sum()))
    _red_terrain = diamond & inside_frame & (_r > 60) & (_r - _g > 25)
    _terrain_ratio = float(_red_terrain.sum()) / _diamond_px
    result["terrain_ratio"] = round(_terrain_ratio, 3)
    if _terrain_ratio > 0.15:
        result["mode"] = "terrain"
        result["reliable"] = False
        _bright_enemy = [c for c in (MINIMAP_ENEMY_COLORS or [])
                         if not (c[0] > c[1] > c[2] and c[0] < 180)]
        d_enemy = _min_dist(_bright_enemy)
    enemy_mask = (diamond & inside_frame & saturated
                  & (((d_enemy <= MINIMAP_COLOR_TOL) & (d_enemy < d_ally))
                     | yellow_dot) & ~blue_dot & ~neutral_bright)
    # v4.0.0 교차검증: 붉은 지형 미니맵 배경 오인 방지. 지형 모드에서는
    # 배경 적갈색과 겹치는 갈색/적갈색 기준색을 이미 제외했고(위), 여기에
    # 분리 기준을 더합니다: 밝은 빨강/주황, 강한 노랑, 채도 뚜렷한 밝은
    # 색만 적 점으로 봅니다. 영상 프레임 실측에서 배경/뷰포트 테두리의
    # 옅은 분홍 픽셀(255,230,215 등, R-G 약25)이 크림색 기준색과 가까워
    # 가짜 무리가 됐는데 이 기준에서 탈락합니다. 검정 모드에서는 갈색
    # 점이 실제 부대(diag6/8/10)라 기준색을 그대로 유지합니다.
    if result.get("mode") == "terrain":
        _bright_red_orange = ((_r >= 170) & (_r - _g >= 55)
                              & (_r - _b >= 90))
        _strong_yellow = yellow_dot & (_g - _b >= 65)
        _saturated_bright = (((_chan_max - _chan_min) >= 55)
                             & (_r - _g >= 35) & (_r >= 170))
        enemy_mask &= (_bright_red_orange | _strong_yellow
                       | _saturated_bright)
    # 뷰포트 흰 사각형 테두리의 옅은 분홍 안티앨리어싱 픽셀 제외:
    # 밝은 직선 마스크를 2px 넓혀 적 점에서 뺍니다.
    if line_mask.any():
        _padded = np.pad(line_mask, 2)
        _line_dilated = np.zeros_like(line_mask)
        for _dy in range(5):
            for _dx in range(5):
                _line_dilated |= _padded[_dy:_dy + rh, _dx:_dx + rw]
        enemy_mask &= ~_line_dilated
    # 아군 기준색의 회청색은 패널/지형과 겹쳐 오탐이 많았습니다.
    # 청록 채도가 뚜렷한 픽셀만 아군으로 봅니다.
    _teal = (_b - _r >= 15) & (_g - _r >= 15)
    ally_mask = diamond & _teal & (((d_ally <= MINIMAP_COLOR_TOL)
                                    & (d_ally <= d_enemy)) | blue_dot)
    result["enemy_px"] = int(enemy_mask.sum())
    result["ally_px"] = int(ally_mask.sum())
    if ally_mask.any():
        ays, axs = np.nonzero(ally_mask)
        result["ally_center"] = (float(axs.mean()), float(ays.mean()))
    coords = np.argwhere(enemy_mask)  # (y, x) 목록
    if len(coords) == 0:
        return result

    scale = w / 1024.0  # 설정 px 값은 창 너비 1024 기준
    gap = max(3.0, float(MINIMAP_CLUSTER_GAP) * scale)
    min_px = max(3, int(round(MINIMAP_MIN_CLUSTER_PX * scale * scale)))
    max_w = rw * float(MINIMAP_MAX_CLUSTER_W)
    max_h = rh * float(MINIMAP_MAX_CLUSTER_H)

    # 격자 해시로 가까운 점끼리 묶습니다 (점 사이 거리 <= gap이면 같은 무리).
    cell = max(1, int(gap))
    grid = {}
    for i, (cy, cx) in enumerate(coords):
        grid.setdefault((int(cx) // cell, int(cy) // cell), []).append(i)
    visited = np.zeros(len(coords), dtype=bool)
    clusters = []
    for start in range(len(coords)):
        if visited[start]:
            continue
        stack = [start]
        visited[start] = True
        members = []
        while stack:
            i = stack.pop()
            members.append(i)
            cy, cx = coords[i]
            gx, gy = int(cx) // cell, int(cy) // cell
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for j in grid.get((gx + dx, gy + dy), ()):
                        if visited[j]:
                            continue
                        oy, ox = coords[j]
                        if (int(ox) - int(cx)) ** 2 + (int(oy) - int(cy)) ** 2 <= gap * gap:
                            visited[j] = True
                            stack.append(j)
        pts = coords[members]  # (y, x)
        bw = int(pts[:, 1].max() - pts[:, 1].min() + 1)
        bh = int(pts[:, 0].max() - pts[:, 0].min() + 1)
        clusters.append((float(pts[:, 1].mean()), float(pts[:, 0].mean()),
                         len(members), bw, bh))
    result["raw_clusters"] = len(clusters)
    max_px = max(80, int(round(float(MINIMAP_MAX_CLUSTER_PX) * scale * scale)))
    ally_c = result.get("ally_center")
    kept = []
    for cx, cy, px, bw, bh in clusters:
        fill = px / max(1.0, float(bw * bh))
        aspect = max(bw, bh) / max(1.0, float(min(bw, bh)))
        # v4.0.2 색상만으로 부족해 크기/형태/위치/군집 밀도를 함께 검증.
        if not (min_px <= px <= max_px and bw <= max_w and bh <= max_h):
            continue
        if aspect > float(MINIMAP_MAX_CLUSTER_ASPECT):
            continue
        if bw * bh >= 400 * scale * scale and fill < float(MINIMAP_MIN_CLUSTER_FILL):
            continue
        if ally_c and ((cx - ally_c[0]) ** 2 + (cy - ally_c[1]) ** 2) ** 0.5 <= max(8.0, 12.0 * scale):
            continue  # 아군 표시와 같은 자리
        kept.append((cx, cy, px))
    kept.sort(key=lambda c: c[0])
    result["clusters"] = kept
    result["units"] = len(kept)
    return result


def battle_sequence_for(units):
    """부대 수에 맞는 처음 순서와 설명을 돌려줍니다. (v3.0)
    1~3부대: F1(굉뇌) -> Q(주박) -> E(뇌전주)
    4부대 이상 또는 판정 실패(0): E(뇌전주, 스턴) 먼저 -> F1(굉뇌) -> Q(주박)
    판정 실패 때 스턴을 먼저 거는 쪽이 안전해서 4부대 이상 순서로 폴백합니다."""
    if 1 <= int(units) <= 3:
        return tuple(BATTLE_SEQ_SMALL), f"{int(units)}부대 (3부대까지 순서)"
    if int(units) >= 4:
        return tuple(BATTLE_SEQ_LARGE), f"{int(units)}부대 (4부대 이상 순서)"
    return tuple(BATTLE_SEQ_LARGE), "판정 실패 -> 4부대 이상 순서로 폴백 (스턴 우선)"



def minimap_cluster_to_screen_ratio(cluster, judge):
    """미니맵 무리 중심을 본화면 커서 비율 (x, y)로 환산합니다. (v3.1)

    cluster: judge_minimap_units의 clusters 원소 (중심x, 중심y, 픽셀수) — 미니맵 영역 안 좌표.
    변환: 흰 사각형 뷰포트(현재 화면에 보이는 범위)가 검출되면 뷰포트 안에서 무리가
    어디쯤인지(u, v)를 구해 본화면 전투 영역(BATTLE_VIEW_RATIO)의 같은 비율 지점으로
    펼칩니다. 뷰포트가 없으면 미니맵 마름모 전체를 기준으로 같은 방식으로 환산합니다.
    그 뒤 TARGET_SCALE(중앙 기준 배율)과 TARGET_OFFSET_RATIO(오프셋)로 보정하고,
    TARGET_CURSOR_CLAMP 범위 안으로 자릅니다 (무리가 뷰포트 밖이면 가장자리 방향).
    반환: (rx, ry, outside, method) — outside는 원래 위치가 뷰포트/미니맵 밖이었는지,
    method는 "viewport" 또는 "diamond" (어느 기준으로 환산했는지).
    한계: 등각 투영 미니맵의 선형 환산이라 근사입니다. 오차는 HP 바 검출 영역을
    넓게 잡아 흡수하고, F6 battle_debug.png로 보고 오프셋/스케일을 보정하세요."""
    cx, cy = float(cluster[0]), float(cluster[1])
    x1, y1, x2, y2 = judge["roi"]
    rw, rh = max(1, x2 - x1), max(1, y2 - y1)
    viewport = judge.get("viewport")
    if viewport:
        vx1, vy1, vx2, vy2 = viewport
        u = (cx - vx1) / max(1.0, float(vx2 - vx1))
        v = (cy - vy1) / max(1.0, float(vy2 - vy1))
        method = "viewport"
    else:
        u = cx / float(rw)
        v = cy / float(rh)
        method = "diamond"
    outside = not (0.0 <= u <= 1.0 and 0.0 <= v <= 1.0)
    vl, vt, vr, vb = (float(BATTLE_VIEW_RATIO[0]), float(BATTLE_VIEW_RATIO[1]),
                      float(BATTLE_VIEW_RATIO[2]), float(BATTLE_VIEW_RATIO[3]))
    rx = vl + u * (vr - vl)
    ry = vt + v * (vb - vt)
    # 보정: 맵 중앙(BATTLE_CURSOR_RATIO) 기준 배율 + 오프셋
    mx, my = float(BATTLE_CURSOR_RATIO[0]), float(BATTLE_CURSOR_RATIO[1])
    rx = mx + (rx - mx) * float(TARGET_SCALE[0]) + float(TARGET_OFFSET_RATIO[0])
    ry = my + (ry - my) * float(TARGET_SCALE[1]) + float(TARGET_OFFSET_RATIO[1])
    cl, ct, cr, cb = (float(TARGET_CURSOR_CLAMP[0]), float(TARGET_CURSOR_CLAMP[1]),
                      float(TARGET_CURSOR_CLAMP[2]), float(TARGET_CURSOR_CLAMP[3]))
    rx = min(max(rx, cl), cr)
    ry = min(max(ry, ct), cb)
    return rx, ry, outside, method, (u, v)


def battle_targets_from_judge(judge):
    """미니맵 판정 결과에서 목표 무리 목록을 만듭니다. (v3.1)
    각 목표: {"ratio": (rx, ry) 본화면 커서 비율, "cluster": 원본 무리,
              "px": 점 픽셀 수, "outside": 뷰포트 밖 여부, "method": 환산 기준}
    순서는 뷰포트 안 무리 먼저, 그 안에서 맵 중앙에 가까운 무리부터입니다.
    전투 맵이 화면보다 커서 일부 무리는 뷰포트 밖에 있을 수 있는데(짭호선
    거북궁사 영상에서 확인), 그런 무리는 커서를 화면 가장자리 방향에 둘 수밖에
    없어 뒤 순서로 미룹니다."""
    mx, my = float(BATTLE_CURSOR_RATIO[0]), float(BATTLE_CURSOR_RATIO[1])
    targets = []
    for cluster in judge.get("clusters") or []:
        rx, ry, outside, method, uv = minimap_cluster_to_screen_ratio(cluster, judge)
        targets.append({"ratio": (rx, ry), "cluster": cluster, "uv": uv,
                        "px": int(cluster[2]), "outside": outside,
                        "edge": bool(outside), "method": method})
    targets.sort(key=lambda t: (bool(t["outside"]),
                                (t["ratio"][0] - mx) ** 2 + (t["ratio"][1] - my) ** 2))
    return targets


def _ratio_dist(a, b):
    return ((float(a[0]) - float(b[0])) ** 2
            + (float(a[1]) - float(b[1])) ** 2) ** 0.5


def is_ally_center_ratio(ratio):
    """아군 중심(PLAYER_CENTER_RATIO) 부근인지. 아군 HP 바를 목표로 잡지 않기 위함."""
    cx, cy = float(PLAYER_CENTER_RATIO[0]), float(PLAYER_CENTER_RATIO[1])
    rx, ry = (float(BATTLE_ALLY_EXCLUDE_RATIO[0]),
              float(BATTLE_ALLY_EXCLUDE_RATIO[1]))
    return (((float(ratio[0]) - cx) / max(rx, 0.01)) ** 2
            + ((float(ratio[1]) - cy) / max(ry, 0.01)) ** 2) <= 1.0


def merge_battle_targets(screen, mini):
    """미니맵 목표 우선으로 본화면 HP바 목표와 합칩니다. (v3.8.1)

    diag8: 본화면 HP바 목표 (0.50,0.42)는 아군 위치였고 미니맵 목표는
    (0.11,0.46)이었는데, 본화면을 앞에 둬서 아군 자리에 스킬을 썼습니다.
    규칙:
    - 미니맵 목표가 있으면 그 순서가 우선입니다.
    - HP바 목표는 미니맵 목표와 BATTLE_HP_NEAR_MINIMAP_DIST 이내로 가까울
      때만 그 미니맵 목표의 위치 보정(직접 본 위치)으로 채택합니다.
      아군 중심 부근 HP바는 미니맵 목표와 아주 가까울 때만 예외로 씁니다.
    - 미니맵 목표와 먼 HP바(아군 등)는 버립니다.
    - 미니맵이 없을 때만 본화면 목표를 쓰되, 아군 중심 부근은 제외합니다."""
    screen = list(screen or [])
    mini = list(mini or [])
    if not mini:
        return [t for t in screen if not is_ally_center_ratio(t["ratio"])]
    merged = []
    used = set()
    for m in mini:
        best_i, best_d = None, None
        for i, t in enumerate(screen):
            if i in used:
                continue
            d = _ratio_dist(t["ratio"], m["ratio"])
            if d > float(BATTLE_HP_NEAR_MINIMAP_DIST):
                continue
            if is_ally_center_ratio(t["ratio"]) and d > 0.10:
                continue  # 아군 HP바로 보이는 것은 위치 보정에 쓰지 않음
            if best_d is None or d < best_d:
                best_i, best_d = i, d
        t = dict(m)
        if best_i is not None:
            used.add(best_i)
            s_t = screen[best_i]
            t["ratio"] = s_t["ratio"]
            t["method"] = f"{m['method']}+{s_t['method']}"
            t["px"] = max(int(m.get("px", 0)), int(s_t.get("px", 0)))
            t["bars"] = s_t.get("bars", 0)
            t["score"] = s_t.get("score", 0.0)
            # v4.0.0: 본화면 HP바가 가장자리에 잘려 있으면 그 표시를 유지해
            # 제외하지 않고 카메라를 그 방향으로 옮기는 근거로 씁니다.
            t["edge"] = bool(s_t.get("edge") or m.get("edge"))
        merged.append(t)
    # v3.8.3 시전 전 본화면 검증: 변환 위치 근처에서 HP 바를 하나도
    # 확인하지 못했는데 본화면에 실제 HP 바 무리가 있으면, 변환이
    # 어긋난 것으로 보고 본화면 위치를 우선합니다 (허공 시전 방지).
    # 미니맵 목표가 전부 뷰포트 밖인데 본화면에 HP 바 무리가 보이면
    # 화면 이동보다 보이는 무리를 먼저 잡습니다 (diag8).
    if screen and merged and all(t.get("outside") for t in merged):
        # 아군 중심 HP바는 본화면 우선 대상에서 제외합니다. diag8/9
        # 시뮬레이션에서 아군 위치 (0.51,0.42)가 다시 선택돼 제자리에
        # 스킬을 쓰는 실패가 재현됐습니다. 보이는 적 무리가 없으면
        # 미니맵 목표를 유지해 방향키 화면 이동으로 넘깁니다.
        for t in screen:
            if is_ally_center_ratio(t["ratio"]):
                continue
            verified = dict(t)
            verified["method"] = f"{t['method']}(본화면 우선)"
            return [verified] + merged
        return merged
    if not any("본화면" in str(t.get("method", "")) for t in merged):
        for i, t in enumerate(screen):
            if i in used or is_ally_center_ratio(t["ratio"]):
                continue
            verified = dict(t)
            verified["method"] = f"{t['method']}(변환과 어긋나 본화면 우선)"
            merged.insert(0, verified)
            break
    return merged


def detect_hp_bars(frame, center_ratio=None, top_ratio=0.06):
    """본화면에서 몬스터 HP 바(가로 막대)를 찾습니다. (v3.1)

    HP 바는 빨간색에서 피해를 입을수록 흰색으로 바뀌어 없어집니다. 그래서
    빨간 부분과 흰 부분을 합친 막대 픽셀이 남아 있으면 살아 있는 것으로 봅니다.
    본화면 빨간 픽셀 총량은 지형 붉은 무늬 때문에 전투 중 수천 개까지 오르내려
    총량만으로는 판정이 부정확합니다. 그래서 가로 막대 패턴 검출을 우선합니다.
    방법: 빨간 픽셀 규칙(R이 크고 G/B보다 확실히 큼)과 흰 픽셀 규칙(밝고 채널
    차이가 작음)으로 마스크를 만들고, 가로로 이어진 줄(run) 중 길이가
    HP_BAR_MIN_LEN~HP_BAR_MAX_LEN이고 세로 두께가 HP_BAR_MAX_THICK 이하인
    얇은 막대만 HP 바로 인정합니다 (지형의 흰 면·UI 덩어리 제외).
    center_ratio를 주면 그 중심 주변 HP_SEARCH_RADIUS_RATIO 반경만 봅니다.
    반환: {"bars": [{"bbox": (x1,y1,x2,y2), "red_px": n, "white_px": n,
                     "cx": 중심x, "cy": 중심y}, ...] (프레임 좌표),
           "red_px": 합계, "white_px": 합계, "alive_px": 빨강+흰 막대 합계,
           "alive": alive_px가 HP_ALIVE_MIN_PX 이상인지,
           "region": 실제로 본 영역 (x1, y1, x2, y2)}
    numpy만으로 계산합니다 (합성 이미지 단위 테스트 가능)."""
    h, w = frame.shape[:2]
    scale = w / 1024.0
    if center_ratio is not None:
        cx = float(center_ratio[0]) * w
        cy = float(center_ratio[1]) * h
        rx = float(HP_SEARCH_RADIUS_RATIO[0]) * w
        ry = float(HP_SEARCH_RADIUS_RATIO[1]) * h
        x1, x2 = max(0, int(cx - rx)), min(w, int(cx + rx))
        y1, y2 = max(0, int(cy - ry)), min(h, int(cy + ry))
    else:
        x1, x2 = 0, w
        # 기본은 상단 UI 제외(0.06). 가장자리 목표 검출(v4.0.0)은
        # top_ratio=HP_EDGE_TOP_RATIO로 상단에 잘린 HP바까지 봅니다.
        y1, y2 = int(h * float(top_ratio)), int(h * 0.84)
    result = {"bars": [], "red_px": 0, "white_px": 0, "alive_px": 0,
              "alive": False, "region": (x1, y1, x2, y2)}
    if x2 - x1 < 10 or y2 - y1 < 5:
        return result
    crop = frame[y1:y2, x1:x2]
    rgb = crop[:, :, ::-1].astype(np.int32)  # 캡처는 BGR, 규칙은 RGB 기준
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    red_mask = ((r >= int(HP_RED_MIN_R))
                & (r - g >= int(HP_RED_DOMINANCE))
                & (r - b >= int(HP_RED_DOMINANCE)))
    white_mask = ((np.minimum(np.minimum(r, g), b) >= int(HP_WHITE_MIN))
                  & (np.maximum(np.maximum(r, g), b)
                     - np.minimum(np.minimum(r, g), b) <= int(HP_WHITE_MAX_SPREAD)))
    # v3.7.6 실측: HP 바는 초록 부분이 큽니다 (아군·적군 모두). 초록만으로는
    # 적군을 구분할 수 없어 alive 판정에는 넣지 않고, 막대 패턴 검출에만 씁니다.
    green_mask = ((g >= 150) & (g - r >= 60) & (g - b >= 60))
    bar_mask = red_mask | white_mask | green_mask
    min_len = max(6, int(round(float(HP_BAR_MIN_LEN) * scale)))
    max_len = max(min_len + 4, int(round(float(HP_BAR_MAX_LEN) * scale)))
    max_thick = max(3, int(round(float(HP_BAR_MAX_THICK) * scale)))

    # 행마다 가로줄(run)을 뽑습니다.
    runs = []  # (y, xs, xe, red_px, white_px)
    for yy in range(bar_mask.shape[0]):
        row = bar_mask[yy]
        if not row.any():
            continue
        edges = np.flatnonzero(np.diff(np.concatenate(([0], row.view(np.int8), [0]))))
        for s, e in zip(edges[0::2], edges[1::2]):
            length = int(e - s)
            if length < min_len or length > max_len:
                continue
            red_px = int(red_mask[yy, s:e].sum())
            white_px = int(white_mask[yy, s:e].sum())
            # 빨간 부분이 전혀 없는 흰 줄은 HP 바 흰 부분일 수도 있지만
            # 지형/UI일 수도 있어, 막대 길이 상한을 더 엄격히 봅니다.
            if red_px == 0 and length > max_len * 0.7:
                continue
            runs.append((yy, int(s), int(e), red_px, white_px, int(green_mask[yy, s:e].sum())))
    # 세로로 붙어 있고 가로로 겹치는 줄끼리 한 막대로 묶습니다.
    runs.sort()
    bars = []
    for run in runs:
        yy, xs, xe, red_px, white_px, green_px = run
        placed = None
        for bar in bars:
            # v3.7.5: 합쳤을 때 두께 상한을 넘으면 새 막대로 분리합니다.
            # HP 바 위에 흰 이펙트/글씨가 붙어 있으면 한 덩어리로 묶여
            # 두께 초과로 버려지던 문제(실전투 화면 2번째 캡처) 방지.
            if (yy - bar["y2"] <= 2 and yy + 1 - bar["y1"] <= max_thick
                    and xs < bar["x2"] and xe > bar["x1"]):
                placed = bar
                break
        if placed is None:
            bars.append({"x1": xs, "y1": yy, "x2": xe, "y2": yy + 1,
                         "red_px": red_px, "white_px": white_px, "green_px": green_px})
        else:
            placed["x1"] = min(placed["x1"], xs)
            placed["x2"] = max(placed["x2"], xe)
            placed["y2"] = yy + 1
            placed["red_px"] += red_px
            placed["white_px"] += white_px
            placed["green_px"] += green_px
    kept = []
    for bar in bars:
        if bar["y2"] - bar["y1"] > max_thick:
            continue  # 두꺼운 덩어리는 HP 바가 아님
        bx1, by1 = x1 + bar["x1"], y1 + bar["y1"]
        bx2, by2 = x1 + bar["x2"], y1 + bar["y2"]
        kept.append({"bbox": (bx1, by1, bx2, by2),
                     "red_px": bar["red_px"], "white_px": bar["white_px"],
                     "green_px": bar.get("green_px", 0),
                     "cx": (bx1 + bx2) / 2.0, "cy": (by1 + by2) / 2.0})
    result["bars"] = kept
    result["red_px"] = int(sum(b["red_px"] for b in kept))
    result["white_px"] = int(sum(b["white_px"] for b in kept))
    result["alive_px"] = result["red_px"] + result["white_px"]
    alive_min = max(8, int(round(float(HP_ALIVE_MIN_PX) * scale * scale)))
    result["alive"] = result["alive_px"] >= alive_min
    return result



def _cluster_points(points, gap_x, gap_y):
    """점 목록 [(x, y, weight, payload), ...]을 가까운 것끼리 묶어 무리 목록 반환."""
    clusters = []
    for pt in points:
        placed = None
        for cl in clusters:
            if any(abs(pt[0] - q[0]) <= gap_x and abs(pt[1] - q[1]) <= gap_y
                   for q in cl):
                placed = cl
                break
        if placed is None:
            clusters.append([pt])
        else:
            placed.append(pt)
    return clusters


def battle_screen_targets(frame, templates=None, hp_result=None):
    """본화면에서 몬스터 무리를 직접 찾습니다. (v3.7.5)

    미니맵 판정이 실패해도 제자리(맵 중앙)에 스킬을 쓰지 않기 위한 폴백입니다.
    1순위: HP 바. 실전투 화면 실측에서 몬스터 HP 바는 길이 약 98px(창 너비
    1030 기준), 두께 약 6px, 빨간 픽셀 약 588개였고 지형의 붉은 줄은 길이
    20px 안팎이라 길이/픽셀 하한으로 뚜렷이 구분됩니다. 피해를 입어 흰 부분이
    늘어도 전체 길이는 유지되므로 빨강+흰 합계로 봅니다.
    2순위: 거북궁사 템플릿 다중 배율 매칭 피크. HP 바 무리와 겹치면 합쳐서
    근거를 'HP바+템플릿'으로 남깁니다.
    반환: battle_targets_from_judge와 같은 형식의 목표 목록
    ({"ratio", "px", "outside", "method", "score"}). 순서는 템플릿 근거가
    있는 무리 먼저, 그다음 적 진영(화면 중앙 우측)에 가까운 순입니다."""
    if not BATTLE_SCREEN_TARGET:
        return []
    h, w = frame.shape[:2]
    scale = w / 1024.0
    min_len = max(24.0, float(HP_TARGET_MIN_LEN_RATIO) * w)
    min_px = max(40, int(round(float(HP_TARGET_MIN_PX) * scale * scale)))
    # v4.0.0: 상단에 잘린 HP바까지 보려면 검출 상단을 HP_EDGE_TOP_RATIO까지
    # 넓혀야 합니다. hp_result가 기본 상단(0.06)으로 만든 것이면 다시 검출합니다.
    if hp_result is not None and hp_result.get("region", (0, 0))[1] <= h * float(HP_EDGE_TOP_RATIO) + 1:
        hp = hp_result
    else:
        hp = detect_hp_bars(frame, top_ratio=float(HP_EDGE_TOP_RATIO))
    e_left, e_top, e_right, e_bottom = (
        float(v) for v in BATTLE_EDGE_TARGET_RATIO)
    frag_min_len = max(8.0, float(HP_EDGE_FRAGMENT_MIN_LEN) * scale)
    frag_min_px = max(12, int(round(float(HP_EDGE_FRAGMENT_MIN_PX)
                                     * scale * scale)))
    bar_pts = []
    for bar in hp["bars"]:
        bx1, by1, bx2, by2 = bar["bbox"]
        length = bx2 - bx1
        px = int(bar["red_px"]) + int(bar["white_px"]) + int(bar.get("green_px", 0))
        cxr, cyr = float(bar["cx"]) / w, float(bar["cy"]) / h
        # 우상단 캐릭터 정보창(HP/MP 바·숫자)은 몬스터 HP바가 아닙니다.
        # 그 아래(y>=0.115)에 걸친 몬스터 바는 그대로 씁니다.
        if cxr > 0.815 and cyr < 0.115:
            continue
        # v4.0.2 diag17에서 (0.04,0.05) 후보가 반복돼 부대 수가 흔들림.
        # 좌상단 UI 영역과 지나치게 얇은 선형 후보는 HP바로 보지 않는다.
        if cxr < float(HP_UI_EXCLUDE_RATIO[0]) and cyr < float(HP_UI_EXCLUDE_RATIO[1]):
            continue
        if (by2 - by1) <= 2 and length >= min_len:
            continue
        if cyr > 0.83:
            continue  # 하단 UI/미니맵 영역
        clipped = (bx1 <= 2 or bx2 >= w - 2
                   or by1 <= h * float(HP_EDGE_TOP_RATIO) + 1)
        edge_zone = (clipped or cxr < e_left or cxr > e_right
                     or cyr < e_top or cyr > e_bottom)
        normal = length >= min_len and px >= min_px and (by2 - by1) >= 3
        # v4.0.0: 가장자리에 잘린 바는 길이·픽셀·두께가 조각나 정상 기준에서
        # 탈락합니다 (영상 053~083에서 목표 0개). 버리지 않고 조각으로 모아
        # 무리 단위로 판정합니다. 안쪽 지형 붉은 줄은 기존대로 제외하고,
        # 하단 UI/채팅 조각 오탐을 막기 위해 조각 완화는 상·좌·우 가장자리만
        # 적용합니다 (하단 정상 바는 edge 표시로 카메라 이동 대상이 됩니다).
        fragment_zone = (clipped or cxr < e_left or cxr > e_right
                         or cyr < e_top)
        fragment = (fragment_zone and length >= frag_min_len and px >= frag_min_px
                    and (int(bar["red_px"]) + int(bar.get("green_px", 0)) >= 10
                         or int(bar["white_px"]) >= 48))
        if not (normal or fragment):
            continue
        bar_pts.append((float(bar["cx"]), float(bar["cy"]), px,
                        (bar, edge_zone, normal, clipped)))
    targets = []
    for cl in _cluster_points(bar_pts, 0.16 * w, 0.14 * h):
        total = sum(q[2] for q in cl) or 1
        if not any(q[3][2] for q in cl):
            # 조각만으로 된 무리: 총량과 빨강+초록이 충분할 때만 목표로 인정
            red_total = sum(int(q[3][0]["red_px"])
                            + int(q[3][0].get("green_px", 0)) for q in cl)
            if (len(cl) < 2
                    or total < float(HP_EDGE_CLUSTER_MIN_PX) * scale * scale
                    or red_total < float(HP_EDGE_CLUSTER_MIN_RED_PX)
                    * scale * scale):
                continue
        cx = sum(q[0] * q[2] for q in cl) / total
        cy = sum(q[1] * q[2] for q in cl) / total
        ratio_x = min(max(cx / w, 0.03), 0.97)
        ratio_y = min(max(cy / h + float(HP_TARGET_CURSOR_DY), 0.05), 0.82)
        # 화면 끝에 잘린 무리는 보이는 조각 중심보다 실제 중심이 더 바깥이라
        # 카메라 이동 방향이 약해지지 않게 비율을 가장자리 쪽으로 당깁니다.
        if any(q[3][0]["bbox"][2] >= w - 2 for q in cl):
            ratio_x = max(ratio_x, 0.88)
        if any(q[3][0]["bbox"][0] <= 2 for q in cl):
            ratio_x = min(ratio_x, 0.12)
        edge = bool(any(q[3][1] for q in cl)
                    or battle_target_is_edge((ratio_x, ratio_y)))
        targets.append({
            "ratio": (ratio_x, ratio_y),
            "px": int(total), "outside": False, "edge": edge,
            "method": "본화면 HP바(가장자리)" if edge else "본화면 HP바",
            "score": 0.0, "bars": len(cl)})
    # 템플릿 피크 (있을 때만). 전투 스프라이트가 필드와 다르면 안 걸릴 수 있어
    # HP 바가 1순위이고 템플릿은 보조 근거입니다.
    tpl_pts = []
    if templates and not targets:  # v3.7.6 속도: HP 바 목표가 있으면 템플릿 생략
        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            y1, y2 = int(h * 0.05), int(h * 0.85)
            roi = gray[y1:y2, :]
            thresh = max(0.62, float(THRESHOLD) - 0.05)
            for scale_tpl in (0.9, 1.05, 1.2):  # v3.7.6 속도: 배율 축소
                for _name, tpl0 in templates:
                    tpl = _scaled_template(tpl0, scale_tpl)
                    th, tw = tpl.shape[:2]
                    if roi.shape[0] < th or roi.shape[1] < tw:
                        continue
                    res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
                    work = res.copy()
                    for _ in range(6):  # 피크를 하나씩 뽑고 주변을 지움 (NMS)
                        _mn, score, _ml, loc = cv2.minMaxLoc(work)
                        if score < thresh:
                            break
                        cx = loc[0] + tw / 2.0
                        cy = y1 + loc[1] + th / 2.0
                        if not any(abs(cx - q[0]) < 0.07 * w
                                   and abs(cy - q[1]) < 0.07 * h for q in tpl_pts):
                            tpl_pts.append((float(cx), float(cy),
                                            int(score * 100), float(score)))
                        sx1 = max(0, loc[0] - tw // 2)
                        sy1 = max(0, loc[1] - th // 2)
                        work[sy1:loc[1] + th // 2 + 1, sx1:loc[0] + tw // 2 + 1] = -1.0
        except Exception:
            tpl_pts = []
    for cl in _cluster_points(tpl_pts, 0.20 * w, 0.18 * h):
        cx = sum(q[0] for q in cl) / len(cl)
        cy = sum(q[1] for q in cl) / len(cl)
        ratio = (min(max(cx / w, 0.03), 0.97), min(max(cy / h, 0.05), 0.82))
        score = max(q[3] for q in cl)
        merged = None
        for t in targets:
            if (abs(t["ratio"][0] - ratio[0]) < 0.18
                    and abs(t["ratio"][1] - ratio[1]) < 0.18):
                merged = t
                break
        if merged is not None:
            merged["method"] = "본화면 HP바+템플릿"
            merged["score"] = float(score)
            # v4.0.0: 커서는 목표 HP바 중심에 둡니다 (템플릿 중심과 평균 내지 않음)
        else:
            targets.append({"ratio": ratio, "px": int(score * 100),
                            "outside": False, "method": "본화면 템플릿",
                            "score": float(score), "bars": 0})
    # HP 바만 있는 무리 중 화면 왼쪽 끝(아군 진영) 것은 뒤로 미룹니다.
    # 아군 HP 바가 보여도 적 무리를 먼저 잡기 위함입니다.
    def _sort_key(t):
        has_tpl = 0 if "템플릿" in t["method"] else 1
        anchor = (0.62, 0.45)
        dist = ((t["ratio"][0] - anchor[0]) ** 2
                + (t["ratio"][1] - anchor[1]) ** 2)
        return (has_tpl, dist)
    targets.sort(key=_sort_key)
    return targets


def save_battle_debug(frame, judge=None, targets=None, reason=""):
    """전투 판정 이미지를 자동 저장합니다. (v3.7.5)

    예전에는 F6을 눌러야만 battle_debug.png/minimap_debug.png가 생겨서
    진단 zip에 전투 화면이 없었습니다. 이제 전투 시작 판정 때 자동으로
    저장해 진단 zip에 포함됩니다. 실패해도 예외를 밖으로 던지지 않습니다."""
    try:
        h, w = frame.shape[:2]
        dbg = frame.copy()
        if judge:
            mx1, my1, mx2, my2 = (int(v) for v in judge["roi"])
            cv2.rectangle(dbg, (mx1, my1), (mx2, my2), (255, 255, 0), 2)
            for cx, cy, _px in judge.get("clusters") or []:
                cv2.circle(dbg, (int(mx1 + cx), int(my1 + cy)), 8, (0, 0, 255), 2)
            mini = frame[my1:my2, mx1:mx2]
            if mini.size:
                big = cv2.resize(mini, None, fx=3, fy=3,
                                 interpolation=cv2.INTER_NEAREST)
                if judge.get("viewport"):
                    vx1, vy1, vx2, vy2 = judge["viewport"]
                    cv2.rectangle(big, (int(vx1) * 3, int(vy1) * 3),
                                  (int(vx2) * 3, int(vy2) * 3), (255, 255, 0), 2)
                for cx, cy, _px in judge.get("clusters") or []:
                    cv2.circle(big, (int(cx * 3), int(cy * 3)), 9, (0, 0, 255), 2)
                cv2.imencode(".png", big)[1].tofile(
                    os.path.join(BASE_DIR, "minimap_debug.png"))
        hp = detect_hp_bars(frame)
        for bar in hp["bars"]:
            bx1, by1, bx2, by2 = (int(v) for v in bar["bbox"])
            cv2.rectangle(dbg, (bx1, by1), (bx2, by2), (0, 255, 0), 1)
        for i, t in enumerate(targets or []):
            tx = int(t["ratio"][0] * w)
            ty = int(t["ratio"][1] * h)
            cv2.drawMarker(dbg, (tx, ty), (0, 0, 255), cv2.MARKER_CROSS, 30, 2)
            cv2.putText(dbg, f"T{i + 1}", (tx + 8, ty - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        cv2.imencode(".png", dbg)[1].tofile(
            os.path.join(BASE_DIR, "battle_debug.png"))
        return True
    except Exception:
        return False


def move_cursor_to_ratio(win, ratio):
    """커서를 창 비율 위치로 옮깁니다. (v3.1)"""
    x = int(win.left + win.width * float(ratio[0]))
    y = int(win.top + win.height * float(ratio[1]))
    smooth_move(x, y)
    return x, y


def move_cursor_to_battle_center(win):
    """커서를 맵 중앙(BATTLE_CURSOR_RATIO 위치)으로 옮깁니다. (v3.0)"""
    x = int(win.left + win.width * float(BATTLE_CURSOR_RATIO[0]))
    y = int(win.top + win.height * float(BATTLE_CURSOR_RATIO[1]))
    smooth_move(x, y)
    return x, y


def check_gauge():
    """F6: 게이지 감시 영역을 빨간 박스로 표시해 gauge_debug.png 로 저장하고,
    게이지 영역만 따로 잘라 gauge_roi.png 로도 저장합니다. (v2.1 진단)
    ROI 좌표와 HSV 범위를 함께 출력하므로, 감시 영역이 실제 포만감 게이지를
    덮고 있는지 눈으로 확인할 수 있습니다. 게이지가 비어 있는데 초록 픽셀이
    많이 나오면 ROI가 게이지가 아닌 다른 초록 UI를 보고 있는 것이고,
    게이지가 차 있는데 0개에 가까우면 ROI가 게이지를 빗나간 것입니다."""
    win = find_window()
    if not win:
        print("[F6] 거상 창을 찾지 못했습니다.")
        return
    apply_profile_for_window(win)  # v3.5: 이 창 프로필 기준
    frame, _l, _t = grab(win)
    h, w = frame.shape[:2]
    count, (x1, y1, x2, y2) = gauge_green_count(frame)
    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 1)
    cv2.imencode(".png", frame)[1].tofile("gauge_debug.png")
    roi = frame[y1:y2, x1:x2]
    if roi.size:
        cv2.imencode(".png", roi)[1].tofile("gauge_roi.png")
    _fill_min = gauge_low_threshold(frame)
    state_txt = "충분" if count > _fill_min else "10% 이하 · 보충 대상"
    print(f"[F6] 창 크기 {w}x{h} / 게이지 ROI 좌표 ({x1}, {y1})-({x2}, {y2}) "
          f"크기 {x2 - x1}x{y2 - y1}px / 비율 {GAUGE_ROI_RATIO}")
    print(f"[F6] HSV 범위 {GAUGE_HSV_LOW} ~ {GAUGE_HSV_HIGH} (게이지 초록색으로 보는 범위)")
    print(f"[F6] 초록 픽셀 {count}개 (보충 기준 {_fill_min} 초과) -> 포만감 {state_txt}, "
          f"gauge_debug.png + gauge_roi.png 저장")
    print(f"[F6] 검정 비율 {black_ratio(frame):.0%} (전투 화면 기준 {BATTLE_BLACK_RATIO:.0%} 이상)")
    # v3.0: 미니맵 부대 판정 진단. 전투 화면에서 누르면 판정 결과와
    # 미니맵 영역 확대본(minimap_debug.png)을 남깁니다. 판정이 틀리면 이 이미지로
    # MINIMAP_ROI_RATIO / 점 색을 보정하세요.
    judge = judge_minimap_units(frame)
    mx1, my1, mx2, my2 = judge["roi"]
    print(f"[F6] 미니맵 판정: {judge['units']}부대 (상대 점 {judge['enemy_px']}px, "
          f"아군 점 {judge['ally_px']}px, 무리 {len(judge['clusters'])}개/원본 {judge['raw_clusters']}개) "
          f"영역 ({mx1}, {my1})-({mx2}, {my2}) 비율 {MINIMAP_ROI_RATIO}")
    for cx, cy, px in judge["clusters"]:
        print(f"[F6]   무리 중심 ({mx1 + cx:.0f}, {my1 + cy:.0f}) 점 {px}px")
    mini = frame[my1:my2, mx1:mx2]
    if mini.size:
        big = cv2.resize(mini, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
        if judge.get("viewport"):
            vx1, vy1, vx2, vy2 = judge["viewport"]
            cv2.rectangle(big, (int(vx1) * 3, int(vy1) * 3), (int(vx2) * 3, int(vy2) * 3), (255, 255, 0), 2)
        for cx, cy, _px in judge["clusters"]:
            cv2.circle(big, (int(cx * 3), int(cy * 3)), 9, (0, 0, 255), 2)
        cv2.imencode(".png", big)[1].tofile("minimap_debug.png")
        print("[F6] minimap_debug.png 저장 (미니맵 3배 확대, 빨간 원 = 무리 중심, "
              "하늘색 사각형 = 흰 사각형 뷰포트)")
    # v3.1: 본화면 목표/HP 바 진단. 미니맵 무리를 본화면으로 환산한 목표 위치와
    # HP 바 검출을 battle_debug.png에 표시합니다. 목표 십자 표시가 몬스터 무리
    # 위에 오는지, HP 바 박스가 실제 HP 바를 덮는지 보고 보정하세요.
    targets = battle_targets_from_judge(judge)
    hp = detect_hp_bars(frame)
    dbg = frame.copy()
    for i, t in enumerate(targets):
        tx, ty = int(t["ratio"][0] * w), int(t["ratio"][1] * h)
        cv2.drawMarker(dbg, (tx, ty), (0, 0, 255), cv2.MARKER_CROSS, 28, 2)
        cv2.putText(dbg, f"T{i + 1}", (tx + 8, ty - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        print(f"[F6]   목표 T{i + 1}: 본화면 비율 ({t['ratio'][0]:.2f}, {t['ratio'][1]:.2f}) "
              f"좌표 ({tx}, {ty}) 환산 기준 {t['method']}"
              f"{' (뷰포트 밖 -> 가장자리)' if t['outside'] else ''}")
        thp = detect_hp_bars(frame, center_ratio=t["ratio"])
        print(f"[F6]     목표 주변 HP 바: 막대 {len(thp['bars'])}개, 빨강 {thp['red_px']}px, "
              f"흰 막대 {thp['white_px']}px -> {'살아 있음' if thp['alive'] else '없음/죽음'}")
    for bar in hp["bars"]:
        bx1, by1, bx2, by2 = bar["bbox"]
        cv2.rectangle(dbg, (bx1, by1), (bx2, by2), (0, 255, 0), 1)
    cv2.imencode(".png", dbg)[1].tofile("battle_debug.png")
    print(f"[F6] HP 바 전체: 막대 {len(hp['bars'])}개, 빨강 {hp['red_px']}px, "
          f"흰 막대 {hp['white_px']}px, battle_debug.png 저장 "
          "(빨간 십자 = 목표 무리, 초록 박스 = HP 바)")


def save_template():
    win = find_window()
    if not win:
        print("[F7] 거상 창을 찾지 못했습니다.")
        return
    apply_profile_for_window(win)  # v3.5: 이 창 프로필 기준
    frame, left, top = grab(win)
    mx, my = pyautogui.position()
    cx, cy = mx - left, my - top
    x1 = max(0, int(cx) - int(TEMPLATE_W) // 2)
    y1 = max(0, int(cy) - int(TEMPLATE_H) // 2)
    crop = frame[y1:y1 + int(TEMPLATE_H), x1:x1 + int(TEMPLATE_W)]
    if crop.size == 0:
        print("[F7] 마우스가 게임 창 밖에 있습니다.")
        return
    os.makedirs(TEMPLATE_DIR, exist_ok=True)
    path = os.path.join(TEMPLATE_DIR, f"{TARGET_NAME}_{int(time.time())}.png")
    cv2.imencode(".png", crop)[1].tofile(path)
    print(f"[F7] 템플릿 저장: {path}")


def save_debug():
    win = find_window()
    if not win:
        print("[F10] 거상 창을 찾지 못했습니다.")
        return
    apply_profile_for_window(win)  # v3.5: 이 창 프로필 기준
    frame, _l, _t = grab(win)
    wst = window_state(win)
    found = detect(frame, load_templates(), win=win, state=wst)
    if MODE.startswith("color"):
        for bx, by, bw, bh in wst["last_boxes"]:
            cv2.rectangle(frame, (bx, by), (bx + bw, by + bh), (255, 0, 0), 1)  # 후보는 파란 박스
        for bx, by, bw, bh in wst["last_burning"]:
            cv2.rectangle(frame, (bx, by), (bx + bw, by + bh), (0, 255, 255), 1)  # 불길(건너뜀)은 노란 박스
        if wst["last_mask"] is not None:
            cv2.imencode(".png", wst["last_mask"])[1].tofile("debug_mask.png")
    if found:
        x, y, w, h = (int(v) for v in found[3])
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 0, 255), 2)
        print(f"[F10] 탐지됨 유사도 {found[2]:.2f}")
    else:
        print("[F10] 탐지된 몬스터 없음")
    cv2.imencode(".png", frame)[1].tofile("debug.png")


def toggle():
    global running
    running = not running
    print("▶ 시작" if running else "■ 정지")


def main():
    if "keytest" in sys.argv:
        print("키 테스트: 아무 키나 눌러 보세요. 종료는 Ctrl+C")
        seen = set()
        while True:
            for vk in range(8, 255):
                if key_down(vk):
                    if vk not in seen:
                        print(f"눌림: VK 0x{vk:02X}")
                        seen.add(vk)
                else:
                    seen.discard(vk)
            time.sleep(0.02)

    print("저장 F7 또는 Insert / 시작·정지 F8 또는 Home / 게이지 확인 F6 또는 PageUp")
    print("디버그 F10 또는 Delete / 종료 F9 또는 End")
    print("이름표 확인 F5 또는 PageDown (몬스터 위에 마우스를 올리고 누르기)")
    print(f"버전 {VERSION} / 탐지 방식: {MODE} / 이름표 확인 후 클릭: {HOVER_VERIFY} / 게이지 즉시 채움: {GAUGE_FIRE_WITHOUT_ARM}")
    w = find_window()
    print(f"게임 창: {w.title if w else '못 찾음 (WINDOW_TITLE 확인 필요)'}")

    prev = {}
    state = {"quit": False, "armed": False, "last_press": 0.0, "retry_at": 0.0}

    def poll():
        """단축키를 직접 확인 (콜백 방식보다 안정적)"""
        if key_down(0x78, 0x23):  # F9, End
            state["quit"] = True
        # (이름, 가상키코드들, 실행할 함수)  F7=0x76 F8=0x77 F6=0x75 F10=0x79
        # Insert=0x2D Home=0x24 PageUp=0x21 Delete=0x2E
        for name, vks, fn in (
            ("저장", (0x76, 0x2D), save_template),
            ("시작·정지", (0x77, 0x24), toggle),
            ("게이지 확인", (0x75, 0x21), check_gauge),
            ("디버그", (0x79, 0x2E), save_debug),
            ("이름표 확인", (0x74, 0x22), check_hover),
        ):
            now = key_down(*vks)
            if now and not prev.get(name, False):
                print(f"[{name} 키 입력 감지]")
                try:
                    fn()
                except Exception:
                    import traceback
                    traceback.print_exc()
            prev[name] = now

    def wait(sec):
        end = time.time() + sec
        while time.time() < end and not state["quit"]:
            poll()
            time.sleep(0.03)

    apply_profile(0)  # v3.5: 단일 실행은 창 #1 프로필
    templates = load_templates()
    print(f"[{TARGET_NAME}] 템플릿 {len(templates)}장 로드")
    if not templates and MODE != "color":
        print(f"먼저 거북궁사 위에 마우스를 올리고 F7 으로 {TARGET_NAME} 템플릿을 저장하세요.")
    last_reload = time.time()

    while not state["quit"]:
        poll()
        if not running:
            time.sleep(0.03)
            continue

        if time.time() - last_reload > 5:  # 새로 저장한 템플릿 자동 반영
            templates = load_templates()
            last_reload = time.time()

        win = find_window()
        if not win:
            print("거상 창을 찾지 못했습니다. 창 모드/제목을 확인하세요.")
            time.sleep(1)
            continue

        frame, left, top = grab(win)
        wst = window_state(win)

        # 전투 화면이면 모든 동작 정지, 필드로 돌아오면 잠시 뒤 재개
        ratio = black_ratio(frame)
        if is_battle_frame(frame, state.get("in_battle")):
            state["battle_hits"] = min(state.get("battle_hits", 0) + 1, 3)
        else:
            state["battle_hits"] = max(state.get("battle_hits", 0) - 1, 0)
        if not state.get("in_battle") and state["battle_hits"] >= 2:
            state["in_battle"] = True
            log_event("#1", f"전투 화면 감지 (검정 {ratio:.0%}) -> 일시정지"
                            + (" (전투 모드는 GUI 실행에서만 동작합니다)" if BATTLE_MODE else ""))
        elif state.get("in_battle") and state["battle_hits"] == 0:
            state["in_battle"] = False
            state["resume_at"] = time.time() + BATTLE_RESUME_DELAY
            log_event("#1", f"필드 복귀 (검정 {ratio:.0%}) -> {BATTLE_RESUME_DELAY:.0f}초 뒤 재개")
        if state.get("in_battle") or is_battle_frame(frame, state.get("in_battle")) or time.time() < state.get("resume_at", 0):
            wait(0.5)
            continue

        # 게이지 감시: 한 번 게이지를 확인한 뒤에만 작동, 없어지면 키 입력
        count, _roi = gauge_green_count(frame)
        _fill_min = gauge_low_threshold(frame)
        if count > _fill_min:
            if not state["armed"]:
                log_event("#1", f"게이지 감시 시작 (초록 픽셀 {count}개)")
            state["armed"] = True
            state["fails"] = 0
            state["warned"] = False
            state["retry_at"] = 0.0
        elif (state["armed"] or GAUGE_FIRE_WITHOUT_ARM) and time.time() - state["last_press"] > GAUGE_MIN_INTERVAL:
            if state.get("fails", 0) >= GAUGE_MAX_RETRY:
                # v2.1: 예전에는 여기서 영원히 멈췄습니다. 쿨다운이 지나면 실패 횟수를
                # 0으로 되돌리고 다시 누릅니다. 게이지가 계속 비어 있으면 절대 포기하지 않습니다.
                if state.get("retry_at", 0.0) and time.time() >= state["retry_at"]:
                    log_event("#1", f"게이지 재시도: {GAUGE_RETRY_COOLDOWN:.0f}초 쿨다운 지남 -> "
                              f"다시 {'+'.join(GAUGE_KEYS)}을 누릅니다")
                    state["fails"] = 0
                    state["warned"] = False
                    state["retry_at"] = 0.0
                elif not state.get("warned"):
                    state["retry_at"] = time.time() + GAUGE_RETRY_COOLDOWN
                    log_event("#1", f"게이지가 안 채워집니다. alt+1 입력이 게임에 안 먹히는지 확인하세요. "
                              f"{GAUGE_RETRY_COOLDOWN:.0f}초 뒤 다시 시도합니다.", level="warning")
                    state["warned"] = True
            else:
                re_frame, _l, _t = grab(win)  # 키를 누르기 직전에 전투 화면인지 한 번 더 확인
                if is_battle_frame(re_frame, state.get("in_battle")):
                    continue
                log_event("#1", f"포만감 10% 이하 (초록 픽셀 {count}/{_fill_min}) -> {'+'.join(GAUGE_KEYS)} x{GAUGE_PRESS_COUNT}")
                _res = press_gauge_keys(win)
                # (v2.6) "실패"는 입력이 게임에 닿지 않은 경우에만 셉니다. 키를 보냈는데
                # 게이지가 안 찬 것은 실패가 아니라 음식이 없거나 채워지는 중일 수 있어,
                # 60초 쿨다운에 들어가지 않고 다음 주기에 다시 누릅니다.
                _input_failed = (not _res.get("activated")
                                 or _res.get("foreground_lost")
                                 or _res.get("failed", 0) >= GAUGE_PRESS_COUNT)
                if _res.get("filled_after"):
                    log_event("#1", f"게이지가 찼습니다 (초록 {_res.get('green_after', 0)}개)")
                    state["fails"] = 0
                    state["warned"] = False
                elif _input_failed:
                    if not _res.get("activated"):
                        # (v2.4) 활성화 실패: 키를 보내지 않았습니다. 실패 횟수는 올리되,
                        # "채우는 중"으로 착각하지 않게 경고로 남깁니다.
                        log_event("#1", "게이지 채움 실패: 창 활성화가 안 돼 키를 보내지 않았습니다.", level="warning")
                    elif _res.get("foreground_lost"):
                        log_event("#1", f"게이지 채움 중단: 다른 창('{_res.get('lost_to') or '알 수 없음'}')이 "
                                        "앞으로 와서 나머지 키를 보내지 않았습니다.", level="warning")
                    state["fails"] = state.get("fails", 0) + 1
                else:
                    state["fails"] = 0
                    state["warned"] = False
                state["armed"] = False
                state["last_press"] = time.time()
                continue

        found = detect(frame, templates, win=win, state=wst)
        if not found and time.time() - state.get("last_log", 0) > 2:
            if MODE == "color":
                log_event("#1", f"몬스터 못 찾음 - 조건에 맞는 흰 덩어리 {int(wst['last_best_score'])}개")
            else:
                log_event("#1", f"몬스터 못 찾음 - 최고 유사도 {wst['last_best_score']:.2f} (기준 {THRESHOLD})")
            state["last_log"] = time.time()
        if found:
            if wst["last_candidates"]:
                cand_list = [(c[1], c[2]) for c in wst["last_candidates"]]  # 캐릭터 가까운 순
            else:
                cand_list = [(found[0], found[1])]
            now = time.time()
            _fail_r = scaled_px(FAIL_RADIUS, win.width)
            wst["failed_spots"][:] = [f for f in wst["failed_spots"] if now - f[2] < FAIL_COOLDOWN]
            tried = 0
            for cx, cy in cand_list:
                ax, ay = left + cx, top + cy
                if any(abs(ax - fx) < _fail_r and abs(ay - fy) < _fail_r for fx, fy, _t in wst["failed_spots"]):
                    continue  # 방금 이름표가 없던 자리는 건너뜀
                if monster_engaged(frame, cx, cy):
                    wst["failed_spots"].append((ax, ay, time.time()))
                    log_event("#1", f"[{TARGET_NAME}] 이미 전투 중인 몬스터 건너뜀 ({ax}, {ay})")
                    continue
                if tried >= MAX_TRIES_PER_SCAN:
                    break
                tried += 1
                if click_target(left, top, cx, cy, win, frame, state=wst):
                    log_event("#1", f"우클릭 ({ax}, {ay})")
                    break
        wait(SCAN_INTERVAL)

    print("종료")



def _set_global(name, value):
    """슬라이더/체크박스 변경값을 전역 설정에 반영 (단일 파일 병합용)."""
    globals()[name] = value
    return value

# ================= UI (gersang_gui.py) =================

GUI_VERSION = VERSION  # v3.7.6: 따로 적으면 옛 버전으로 남음 (진단 status 불일치 원인)
MAX_WINDOWS = 4
FONT = "Malgun Gothic"
# v2.5 팔레트: 더 깊고 차분한 다크 테마, 카드와 배경의 대비를 키움
BG = "#14161d"
CARD = "#1e222e"
CARD2 = "#282e3d"
BORDER = "#323a4d"
TEXT = "#eef1f6"
MUTED = "#9aa3b5"
ACCENT = "#4f8cff"
ACCENT_H = "#6aa0ff"
START = "#22b573"
START_H = "#2fd184"
GREEN = "#3ddc97"
ORANGE = "#ffb454"
RED = "#ff6b6b"
RED_H = "#ff8585"
GRAY = "#5b6275"

ui_q = queue.Queue()


def load_app_icon(root):
    """NoriTool 아이콘을 창 아이콘으로. 파일이 없어도 조용히 넘어간다."""
    import os
    here = globals().get("BASE_DIR", ".")
    resource = globals().get("RESOURCE_DIR", here)
    # Windows 작업 표시줄 아이콘은 .ico를 iconbitmap으로 걸어야 바뀐다.
    for name in ("NoriTool 아이콘.ico", "NoriTool.ico"):
        path = next((os.path.join(d, name) for d in (here, resource)
                     if os.path.exists(os.path.join(d, name))), os.path.join(here, name))
        if os.path.exists(path):
            try:
                root.iconbitmap(path)
                break
            except Exception:
                pass
    for name in ("NoriTool 아이콘.png", "NoriTool.png"):
        path = next((os.path.join(d, name) for d in (here, resource)
                     if os.path.exists(os.path.join(d, name))), os.path.join(here, name))
        if os.path.exists(path):
            try:
                img = tk.PhotoImage(file=path)
                root.iconphoto(True, img)
                root._app_icon = img  # 가비지 컬렉션 방지
                return True
            except Exception:
                pass
    return False


def fmt_time(sec):
    sec = int(max(0, sec))
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


class QueueWriter:
    """print 출력을 화면 로그로 보내기 위한 가짜 stdout"""

    def __init__(self):
        self.buf = ""

    def write(self, s):
        self.buf += s
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            if line.strip():
                ui_q.put(("log", line))

    def flush(self):
        pass


def detect_mana_bar(frame):
    """전투 우측 상단 정보창의 MP 바 비율 (v3.9.2).
    반환: MP 비율(0~1) 또는 None(정보창 없음 -> 판단 안 함).
    HP 바(주황)가 보여야 정보창이 있는 것으로 봅니다."""
    try:
        h, w = frame.shape[:2]
        x0, x1 = int(w * 0.80), int(w * 0.95)
        y0, y1 = int(h * 0.04), int(h * 0.11)
        roi = frame[y0:y1, x0:x1].astype(int)
        # frame은 BGR
        hp_mask = ((abs(roi[:, :, 2] - 158) < 50) & (abs(roi[:, :, 1] - 64) < 45)
                   & (abs(roi[:, :, 0] - 26) < 45))
        hp = hp_mask.sum()
        # 정보창 HP 바는 얇은 가로줄(높이 8px 이하). 지형/아이콘 오탐 제외
        rows = hp_mask.any(axis=1)
        if rows.sum() > max(8, int(10 * h / 797.0)):
            return None
        mp = ((abs(roi[:, :, 2] - 90) < 40) & (abs(roi[:, :, 1] - 113) < 40)
              & (abs(roi[:, :, 0] - 148) < 45)).sum()
        scale = (w / 1030.0) * (h / 797.0)
        if hp < 150 * scale:
            return None
        return min(1.0, float(mp) / max(1.0, 500.0 * scale))
    except Exception:
        return None


def early_retreat_decision(initial_big, left_bars, low_since, now,
                           max_left=None, wait_sec=None, white_ratios=None,
                           max_white_ratio=None):
    """조기 퇴각 판단 (v3.7.8). 반환: (퇴각할지, 새 low_since).
    큰 무리로 시작했는데 남은 HP 바가 max_left 이하로 줄고, 그 상태가
    wait_sec 이상 이어지면 True. 처음부터 소수(initial_big=False)면 안 함.
    남은 바의 흰색(피해) 비율이 하나라도 높으면 이미 많이 깎인 것이라
    끝까지 잡습니다. 전부 거의 빨강(범위 밖 잔존)일 때만 조기 퇴각."""
    if max_left is None:
        max_left = BATTLE_EARLY_RETREAT_MAX_LEFT
    if wait_sec is None:
        wait_sec = BATTLE_EARLY_RETREAT_WAIT_SEC
    if max_white_ratio is None:
        max_white_ratio = BATTLE_EARLY_RETREAT_MAX_WHITE_RATIO
    if not BATTLE_EARLY_RETREAT or not initial_big:
        return False, None
    if left_bars is None or left_bars < 1 or left_bars > int(max_left):
        return False, None
    if white_ratios and any(float(r) > float(max_white_ratio) for r in white_ratios):
        return False, None  # 많이 깎인 잔존은 끝까지 잡음
    if low_since is None:
        return False, now
    return (now - float(low_since) >= float(wait_sec)), low_since


class Engine:
    """탐지·클릭 루프 (별도 스레드). 거상 창을 번갈아 한 번씩 처리한다."""

    def __init__(self):
        self.running = False
        self.stop = False
        self.gauge_on = True
        self.enabled = {}          # 창 번호(0부터) -> 사용 여부
        self.states = {}           # 창 핸들 -> 창별 상태
        self.stats = {"tries": 0, "clicks": 0}
        self.battle_done = 0       # v3.0: 전투 모드로 마친 전투 완료 횟수
        self.item_total = 0        # 선조의 영혼석 누적 개수
        self.item_events = 0       # 획득창이 뜬 횟수
        self.templates_by_profile = {name: load_templates(name) for name in PROFILE_DEFS}
        self.templates = self.templates_by_profile.get(profile_name_for(0), [])
        self.alert_templates = load_alert_templates()
        self.item_templates = load_item_templates()
        self.last_reload = time.time()
        self.last_beep = 0.0
        self.gui_hwnd = None  # v2.4: 도우미 창 HWND (App이 설정). 포그라운드가 도우미 창인지 진단용
        self._main_block_logged = False  # v3.9.4: 석사자 입력 중단/재개 로그를 전환 때만 남김
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def new_state(self):
        return {"armed": False, "last_press": 0.0, "hits": 0, "in_battle": False, "resume_at": 0.0,
                "alert_hits": 0, "in_alert": False, "alert_kind": "", "alert_last_notify": 0.0, "last_alert_check": 0.0, "fails": 0, "warned": False, "dbg": 0.0,
                "item_hits": 0, "item_seen": False, "item_best": 0.0, "retry_at": 0.0,
                "no_fill_cycles": 0, "no_fill_warned": False,  # v2.6: 키는 보냈는데 게이지가 안 찬 횟수
                # v3.0 전투 모드 상태: phase = None / wait_judge / open / repeat / timeout
                "battle_phase": None, "battle_units": None, "battle_seq": [],
                "battle_step": 0, "battle_repeat_idx": 0, "battle_next_at": 0.0,
                "battle_judge_at": 0.0, "battle_started_at": 0.0, "battle_last_warn": 0.0,
                # v3.1 목표 무리 추적 상태
                "battle_targets": [], "battle_target_ratio": None,
                "battle_no_target": False, "battle_search_pans": 0,
                "battle_edge_pan_streak": 0, "battle_edge_pan_dir": (),
                "battle_target_seen_alive": False, "battle_hp_low": 0,
                "battle_track_at": 0.0, "battle_done_targets": [], "battle_judge_tries": 0,
                "profile": None, "last_click_at": 0.0, "last_field_click_at": 0.0,
                "stuck_warned": False,
                "item_total": 0, "overlap_warned": False, "battle_warned": False,
                "gauge_empty": False, "gauge_empty_streak": 0, "gauge_empty_since": 0.0,
                "battle_field_since": 0.0, "battle_field_gauge": False, "battle_field_frames": 0, "battle_evidence_log_at": 0.0, "battle_units_candidate": None, "battle_units_pending": None, "battle_units_pending_hits": 0,
                "pending_battle_until": 0.0, "err_count": 0, "skip_until": 0.0,
                "next_step_at": 0.0}

    def status(self, text, color):
        ui_q.put(("status", text, color))

    def wstat(self, idx, text, color, detail=""):
        ui_q.put(("wstat", idx, text, color, detail))

    def nap(self, sec):
        end = time.time() + sec
        while time.time() < end and not self.stop and self.running:
            time.sleep(0.03)

    def beep(self):
        if time.time() - self.last_beep > 3:
            try:
                winsound.Beep(1200, 200)
                winsound.Beep(900, 200)
            except Exception:
                pass
            self.last_beep = time.time()

    def loop(self):
        while not self.stop:
            if not self.running:
                time.sleep(0.05)
                continue
            try:
                self.cycle()
            except Exception:
                traceback.print_exc()
                time.sleep(1)

    def _main_battle_active(self, wins):
        """v3.9.4 주 화면(거북궁사) 전투 여부.

        거북궁사 창이 전투 중이면 석사자 창은 step 자체를 호출하지 않아
        클릭·키·게이지 입력이 전투 입력과 섞이지 않게 합니다. 전투 화면을
        처음 본 주기(hits만 오른 상태)도 전투로 봅니다. 꺼진 거북궁사
        창이나 거북궁사 창이 없을 때는 석사자를 막지 않습니다."""
        for idx, win in enumerate(wins):
            if profile_name_for(idx) != "거북궁사":
                continue
            if not self.enabled.get(idx, True):
                continue
            st = self.states.get(getattr(win, "_hWnd", idx)) or {}
            if st.get("in_battle") or st.get("battle_phase") or st.get("hits", 0) > 0:
                return True
        return False


    def _update_alert_state(self, idx, st, frame):
        """검증 팝업 상태 갱신 (step과 차단 중 석사자 확인이 공통 사용).

        팝업이 뜨면 in_alert를 켜고 즉시 텔레그램 알림을 보냅니다. 다른
        창 step도 any(in_alert)를 보고 wait로 멈추므로 전체 창이 정지합니다.
        반환: "alert"(이 창 팝업) / "wait"(다른 창 팝업) / None."""
        tag = f"#{idx + 1}"
        _now_a = time.time()
        if st.get("in_alert") or _now_a - st.get("last_alert_check", 0.0) >= 0.25:
            st["last_alert_check"] = _now_a
            found_alert = detect_alert_kind(frame, self.alert_templates)
        else:
            found_alert = None
        if found_alert:
            st["alert_hits"] = min(st["alert_hits"] + 1, 3)
            st["alert_kind"] = found_alert[0]
        else:
            st["alert_hits"] = max(st["alert_hits"] - 1, 0)
        if not st["in_alert"] and found_alert:
            st["in_alert"] = True
            st["alert_last_notify"] = time.time()
            kind, score, _name = found_alert
            log_event(tag, f"{kind} 팝업 감지 (유사도 {score:.2f}) -> 모든 창 정지. "
                           "직접 해결해 주세요.", level="warning")
            notify_telegram(f"[NoriTool] {tag} {kind} 팝업이 떴습니다. "
                            "모든 창을 정지했습니다. 직접 해결해 주세요.",
                            key=f"popup_{kind}", force=True)
        elif st["in_alert"] and st["alert_hits"] == 0:
            st["in_alert"] = False
            st["resume_at"] = time.time() + 3.0
            log_event(tag, f"{st.get('alert_kind') or '검증'} 팝업이 사라졌습니다 -> 3초 뒤 재개")
            notify_telegram(f"[NoriTool] {tag} {st.get('alert_kind') or '검증'} "
                            "팝업이 사라져 재개합니다.", key="popup_resolved",
                            force=True)
        elif st["in_alert"] and time.time() - st.get("alert_last_notify", 0.0) >= float(ALERT_RENOTIFY_SEC):
            st["alert_last_notify"] = time.time()
            kind = st.get("alert_kind") or "검증 팝업"
            log_event(tag, f"{kind} 팝업이 아직 떠 있습니다 -> 재알림", level="warning")
            notify_telegram(f"[NoriTool] {tag} {kind} 팝업이 아직 해결되지 "
                            "않았습니다. 직접 해결해 주세요.",
                            key=f"popup_{kind}", force=True)
        if st["in_alert"]:
            self.wstat(idx, "팝업 · 직접 해결", RED, "알림음이 울립니다")
            self.beep()
            return "alert"
        if any(s2["in_alert"] for s2 in self.states.values()):
            self.wstat(idx, "다른 창 팝업 · 대기", ORANGE, "")
            return "wait"
        return None

    def _check_blocked_alert(self, idx, win, st):
        """v3.9.5: 거북궁사 전투 중 차단된 석사자 창의 팝업만 확인.

        클릭·키·창 활성화는 하지 않고 grab(win) 캡처만 합니다. 캡처는
        last_alert_check 기준 0.25초 간격으로 제한합니다. 팝업이 감지되면
        step과 같은 _update_alert_state로 in_alert를 켜고 즉시 알림해
        거북궁사 포함 전체 창이 다음 주기부터 멈춥니다."""
        now = time.time()
        if now - st.get("last_alert_check", 0.0) < 0.25:
            if st.get("in_alert"):
                return "alert"
            if any(s2.get("in_alert") for s2 in self.states.values()):
                return "wait"
            return None
        try:
            frame, _left, _top = grab(win)
        except Exception as e:
            st["last_alert_check"] = now
            log_event(f"#{idx + 1}", f"차단 중 팝업 확인 캡처 실패, 다음 주기 재시도: {e}",
                      level="warning")
            if st.get("in_alert"):
                return "alert"
            if any(s2.get("in_alert") for s2 in self.states.values()):
                return "wait"
            return None
        return self._update_alert_state(idx, st, frame)

    def cycle(self):
        if time.time() - self.last_reload > 5:
            self.templates_by_profile = {name: load_templates(name) for name in PROFILE_DEFS}
            self.templates = self.templates_by_profile.get(profile_name_for(0), [])
            self.alert_templates = load_alert_templates()
            self.item_templates = load_item_templates()
            self.last_reload = time.time()

        try:
            wins = find_windows()[:MAX_WINDOWS]
        except Exception as e:
            log_event("", f"게임 창 찾기 실패, 다음 주기에 재시도: {e}", level="warning")
            time.sleep(1)
            return
        ui_q.put(("wcount", len(wins)))
        if not wins:
            self.status("게임 창 없음", RED)
            time.sleep(1)
            return

        alive = {getattr(w, "_hWnd", i) for i, w in enumerate(wins)}
        for key in list(self.states):
            if key not in alive:
                del self.states[key]  # 닫힌 창의 상태는 지움 (팝업 상태가 남아 멈추는 것 방지)
        prune_window_states(alive)  # v2: 봇 쪽 창별 탐지 상태도 함께 정리

        results = []
        # v3.9.4: 주 화면은 무조건 거북궁사입니다. 거북궁사 창을 매 주기
        # 먼저 처리해 전투 진입을 그 주기 안에 확정하고, 같은 주기의
        # 석사자 입력까지 막을 수 있게 합니다.
        # v3.6: 같은 프로필 안에서는 포만감이 빈 창을 먼저 처리합니다.
        order = sorted(range(len(wins)), key=lambda i: (
            0 if profile_name_for(i) == "거북궁사" else 1,
            0 if (self.states.get(getattr(wins[i], "_hWnd", i), {}).get("gauge_empty")
                  and not self.states.get(getattr(wins[i], "_hWnd", i), {}).get("in_battle"))
            else 1, i))
        for idx in order:
            win = wins[idx]
            if self.stop or not self.running:
                return
            if not self.enabled.get(idx, True):
                _st_off = self.states.get(getattr(win, "_hWnd", idx))
                if _st_off is not None:
                    _st_off["in_alert"] = False
                    _st_off["alert_hits"] = 0
                self.wstat(idx, "꺼짐", GRAY, profile_name_for(idx))
                continue
            # v3.9.4: 거북궁사 전투 중에는 석사자 창 입력을 중단합니다.
            # step을 호출하지 않으므로 우클릭·전투키·게이지 alt+1이 모두
            # 나가지 않고, 거북궁사 전투가 끝난 뒤 주기부터 다시 처리합니다.
            if profile_name_for(idx) != "거북궁사" and self._main_battle_active(wins):
                if not self._main_block_logged:
                    self._main_block_logged = True
                    log_event("", "거북궁사 전투 중 -> 석사자 창 입력 중단 (주 화면 우선)")
                # v3.9.5: 입력은 중단하되 검증 팝업은 캡처만으로 확인합니다.
                # 팝업이 뜨면 in_alert+텔레그램으로 전체 창이 즉시 멈춥니다.
                st_blocked = self.states.setdefault(getattr(win, "_hWnd", idx),
                                                    self.new_state())
                alert_result = self._check_blocked_alert(idx, win, st_blocked)
                if alert_result:
                    results.append(alert_result)
                    continue
                self.wstat(idx, "거북궁사 전투 중 · 대기", ORANGE,
                           f"{profile_name_for(idx)} · 입력 중단")
                results.append("battle")
                continue
            if self._main_block_logged and not self._main_battle_active(wins):
                self._main_block_logged = False
                log_event("", "거북궁사 전투 종료 -> 석사자 창 처리 재개")
            st = self.states.setdefault(getattr(win, "_hWnd", idx), self.new_state())
            if not st.get("last_click_at"):
                st["last_click_at"] = time.time()
            # v3.5: 창이 겹치면 아래 창 캡처가 위 창에 가려져 포만감/탐지가 틀어진다.
            overlapped = any(
                j != idx and win.left < o.left + o.width and o.left < win.left + win.width
                and win.top < o.top + o.height and o.top < win.top + win.height
                for j, o in enumerate(wins))
            if overlapped and not st.get("overlap_warned"):
                st["overlap_warned"] = True
                log_event(f"#{idx + 1}", "다른 게임 창과 겹쳐 있습니다. 아래 창은 캡처가 가려져 "
                                         "포만감·몬스터 탐지가 틀어질 수 있으니 창을 겹치지 않게 배치하세요.",
                          level="warning")
            elif not overlapped:
                st["overlap_warned"] = False
            # v3.5: 오래 클릭이 없으면 멈춘 것으로 보고 알림 (음식 부족/자리 이탈/팝업 등)
            if (STUCK_ALERT_MIN and not st.get("stuck_warned")
                    and time.time() - st["last_click_at"] > float(STUCK_ALERT_MIN) * 60):
                st["stuck_warned"] = True
                log_event(f"#{idx + 1}", f"[{profile_name_for(idx)}] {STUCK_ALERT_MIN}분 동안 몬스터 클릭이 없습니다. "
                                         "포만감 음식, 사냥 자리, 팝업을 확인하세요.", level="warning")
                notify_telegram(f"[NoriTool] #{idx + 1} [{profile_name_for(idx)}] "
                                f"{STUCK_ALERT_MIN}분 동안 클릭이 없습니다. "
                                "포만감 음식·사냥 자리·팝업을 확인하세요.",
                                key=f"stuck_{idx}")
                self.beep()
            # v3.5: 창 프로필이 바뀌었으면 전투 상태를 초기화 (이전 프로필 잔재 방지)
            pname = profile_name_for(idx)
            if st.get("profile") != pname:
                if st.get("profile") is not None:
                    log_event(f"#{idx + 1}", f"프로필 변경: {st.get('profile')} -> {pname}")
                st["profile"] = pname
                st["battle_phase"] = None
                st["battle_units"] = None
                st["in_battle"] = False
                st["hits"] = 0
            # v3.7 효율: 반자사 전투 중인 창은 0.5초 간격으로만 확인합니다.
            # 전투 모드(거북궁사) 창과 필드 창은 매 주기 처리합니다.
            if (st.get("in_battle") and not st.get("battle_phase")
                    and time.time() < st.get("next_step_at", 0.0)):
                results.append("battle")
                continue
            if time.time() < st.get("skip_until", 0.0):
                continue  # 오류가 반복된 창은 잠시 건너뜀 (다른 창은 계속)
            try:
                results.append(self.step(idx, win, st))
                st["err_count"] = 0
                if st.get("in_battle") and not st.get("battle_phase"):
                    st["next_step_at"] = time.time() + 0.5
            except Exception as e:
                st["err_count"] = int(st.get("err_count", 0)) + 1
                log_event(f"#{idx + 1}", f"창 처리 오류 ({st['err_count']}회째), 이 창만 건너뜁니다: {e}",
                          level="warning")
                try:
                    _logger.exception("창 #%s 처리 오류", idx + 1)
                except Exception:
                    pass
                if st["err_count"] >= 3:
                    st["skip_until"] = time.time() + 5.0
                    st["err_count"] = 0
                    log_event(f"#{idx + 1}", "오류가 반복돼 이 창을 5초간 건너뜁니다.", level="warning")
                    notify_telegram(f"[NoriTool] #{idx + 1} 창 처리 오류가 반복되고 "
                                    f"있습니다: {e}", key=f"error_{idx}")

        if "alert" in results or "wait" in results:
            self.status("팝업 · 직접 해결", RED)
        elif results and all(r == "battle" for r in results):
            self.status("전투 중", ORANGE)
        else:
            self.status(f"작동 중 · {len(wins)}창", GREEN)
        # v3.7 효율: 전부 반자사 전투 중이면 주기를 늘려 캡처 부담을 줄입니다.
        if results and all(r == "battle" for r in results) and not any(
                s.get("battle_phase") for s in self.states.values()):
            self.nap(max(float(SCAN_INTERVAL), 0.4))
        else:
            self.nap(SCAN_INTERVAL)


    def start_battle(self, idx, win, st, tag):
        """전투 화면을 처음 감지했을 때 한 번 부릅니다. (v3.0)
        전투 모드가 켜져 있으면 미니맵 판정 대기로 들어가고, 꺼져 있으면
        기존 반자사 동작(전투 진입 시 1 -> h)을 그대로 합니다."""
        st["battle_started_at"] = time.time()
        st["battle_warned"] = False
        if not BATTLE_MODE:
            press_battle_keys(win)
            return
        now = time.time()
        st["battle_phase"] = "wait_judge"
        st["battle_units"] = None
        st["battle_seq"] = []
        st["battle_step"] = 0
        st["battle_repeat_idx"] = 0
        st["battle_started_at"] = now
        st["battle_targets"] = []
        st["battle_target_ratio"] = None
        st["battle_target_seen_alive"] = False
        st["battle_hp_low"] = 0
        st["battle_track_at"] = 0.0
        st["battle_done_targets"] = []
        st["battle_judge_tries"] = 0
        st["battle_retreat_done"] = False
        st["battle_pan_tries"] = 0
        st["battle_center_panned"] = False
        st["battle_center_pan_tries"] = 0
        st["battle_pan_streak"] = 0
        st["battle_pan_dir"] = ()
        st["battle_vp_gain"] = float(VIEWPORT_ALIGN_GAIN)
        st["battle_vp_prev_err"] = None
        st["map_center_prev_err"] = None
        st["map_center_gain"] = float(VIEWPORT_ALIGN_GAIN)
        st["battle_vp_locked_target"] = None
        st["battle_vp_started_at"] = None
        st["battle_initial_big"] = False
        st["battle_peak_bars"] = 0
        st["battle_low_since"] = None
        st["battle_mana_low"] = 0
        st["battle_no_target"] = False
        st["battle_search_pans"] = 0
        st["battle_edge_pan_streak"] = 0
        st["battle_edge_pan_dir"] = ()
        st["battle_field_since"] = 0.0
        st["battle_field_gauge"] = False
        st["battle_field_frames"] = 0
        st["battle_units_candidate"] = None
        st["battle_units_pending"] = None
        st["battle_units_pending_hits"] = 0
        st["battle_judge_at"] = now + float(BATTLE_JUDGE_DELAY)
        log_event(tag, "전투 모드: 즉시 미니맵으로 부대 수 판정" if float(BATTLE_JUDGE_DELAY) <= 0 else f"전투 모드: {float(BATTLE_JUDGE_DELAY):.2f}초 뒤 미니맵으로 부대 수 판정")

    def _battle_set_target(self, win, st, tag, target, reason):
        """목표 무리를 정하고 커서를 그 위치로 옮깁니다. (v3.1)
        v4.0.0: 목표가 없으면 커서를 맵 중앙으로 옮기지 않습니다. 중앙에
        스킬을 쓰지 않고 battle_no_target 상태로 카메라 재판정/이동 후
        재탐색합니다 (오프닝의 맵 중앙 시전은 기본 틀이라 그대로)."""
        st["battle_target_ratio"] = target["ratio"] if target else None
        st["battle_no_target"] = target is None
        if target is not None:
            st["battle_search_pans"] = 0
        st["battle_pan_streak"] = 0
        st["battle_target_seen_alive"] = False
        st["battle_hp_low"] = 0
        if target:
            cx, cy = move_cursor_to_ratio(win, target["ratio"])
            _outside = " (뷰포트 밖이라 가장자리 방향)" if target.get("outside") else ""
            _edge = " (가장자리 목표, 카메라 이동 대상)" if battle_target_is_edge(target) else ""
            _score = ", 유사도 %.2f" % target["score"] if target.get("score") else ""
            log_event(tag, f"목표 무리 {reason}: 본화면 비율 "
                           f"({target['ratio'][0]:.2f}, {target['ratio'][1]:.2f}) "
                           f"좌표 ({cx}, {cy}), 근거 {target['method']}"
                           f"{_outside}{_edge}{_score}")
        else:
            log_event(tag, f"목표 무리 없음 ({reason}) -> 중앙에 시전하지 않고 "
                           "카메라 재판정/이동 후 재탐색합니다",
                      level="warning")

    def _battle_all_targets(self, st, frame, judge=None, hp_result=None):
        """미니맵 목표와 본화면(HP바/템플릿) 목표를 합쳐 반환합니다. (v3.8.1)
        미니맵 목표가 우선이고, HP바는 미니맵 목표와 가까울 때만 위치 보정에
        씁니다 (아군 HP바를 목표로 잡는 diag8 문제 방지).
        반환: (targets, screen_targets, minimap_targets)"""
        templates = []
        try:
            templates = self.templates_by_profile.get(
                st.get("profile") or TARGET_NAME) or []
        except Exception:
            templates = []
        screen = []
        try:
            screen = battle_screen_targets(frame, templates, hp_result=hp_result)
        except Exception:
            screen = []
        mini = battle_targets_from_judge(judge) if judge else []
        for t in mini:
            t["method"] = f"미니맵({t['method']})"
        # 지형 미니맵은 갈색 배경색을 적 점으로 쓰지 않습니다. v4.0.5부터
        # 색상·군집 필터를 모두 통과한 노란 적 점 군집은 위치/부대 수 근거로
        # 살리고, 군집이 없을 때만 본화면 HP바로 폴백합니다.
        if judge and judge.get("mode") == "terrain":
            # 지형 배경의 갈색 픽셀은 계속 제외하되, 노란 점 색·군집 형태
            # 필터를 통과한 미니맵 무리는 적 위치의 우선 근거로 사용합니다.
            # 무리가 없을 때만 화면 HP바 후보로 폴백합니다.
            if judge.get("clusters"):
                merged = merge_battle_targets(screen, mini)
                # 미니맵 목표가 뷰포트 밖일 때 고립된 가장자리 HP바 하나를
                # 적으로 우선 채택하던 오검출을 막습니다. 실제 미니맵 무리를
                # 추적하고, 가까운 HP바 보정만 merge 결과로 유지합니다.
                merged = [t for t in merged
                          if "미니맵" in str(t.get("method", ""))]
                return merged, screen, mini
            # 군집 판정이 없을 때는 화면 가장자리의 단일 조각 HP바를 버립니다.
            # 중앙/복수 HP바 무리만 신뢰하고, 없으면 목표 재탐색으로 보냅니다.
            safe_screen = [t for t in screen
                           if not (battle_target_is_edge(t)
                                   and int(t.get("bars", 0)) < 2)]
            return merge_battle_targets(safe_screen, []), safe_screen, mini
        return merge_battle_targets(screen, mini), screen, mini

    def _battle_edge_pan(self, win, st, tag, target, now):
        """가장자리 목표 방향으로 카메라를 옮겨 화면 안으로 들입니다. (v4.0.0)
        반환 "pan"(이동 후 재판정, 이번 틱 시전 없음) 또는 "target"(이동 상한
        도달이라 가장자리 목표 위에 커서를 두고 시전)."""
        ratio = target["ratio"]
        streak = int(st.get("battle_edge_pan_streak", 0))
        if streak >= int(BATTLE_EDGE_PAN_TRIES):
            st["battle_target_ratio"] = ratio
            st["battle_no_target"] = False
            move_cursor_to_ratio(win, ratio)
            log_event(tag, f"가장자리 목표 ({ratio[0]:.2f}, {ratio[1]:.2f}) 카메라 "
                           f"이동 상한 {int(BATTLE_EDGE_PAN_TRIES)}회 도달 -> "
                           "목표 위에 커서를 두고 시전합니다", level="warning")
            return "target"
        plan = camera_pan_plan(ratio)
        if not plan:
            st["battle_target_ratio"] = ratio
            st["battle_no_target"] = False
            st["battle_edge_pan_streak"] = 0
            move_cursor_to_ratio(win, ratio)
            return "target"
        # 직전 이동과 반대 방향이면 과이동으로 보고 절반만 이동 (진동 방지)
        gain_scale = 0.5 if pan_opposite(
            [n for n, _t in plan], st.get("battle_edge_pan_dir")) else 1.0
        plan, _hold, method_used = pan_camera_to_target(
            win, ratio, gain_scale=gain_scale)
        predicted = predicted_ratio_after_pan(ratio, plan)
        st["battle_edge_pan_streak"] = streak + 1
        st["battle_edge_pan_dir"] = tuple(n for n, _t in plan)
        st["battle_pan_dir"] = st["battle_edge_pan_dir"]
        st["battle_target_ratio"] = predicted
        st["battle_no_target"] = False
        st["battle_search_pans"] = 0
        st["battle_hp_low"] = 0
        st["battle_track_at"] = now + float(VIEWPORT_ALIGN_WAIT)
        log_event(tag, f"E·R 중 가장자리 목표 ({ratio[0]:.2f}, {ratio[1]:.2f}) "
                       f"근거 {target.get('method', '-')} -> 그 방향으로 카메라 이동 "
                       f"{'+'.join(f'{n} {t:.2f}초' for n, t in plan)} "
                       f"(방식 {method_used}, 연속 {st['battle_edge_pan_streak']}/"
                       f"{int(BATTLE_EDGE_PAN_TRIES)}회), 커서는 예측 목표 위치 "
                       f"({predicted[0]:.2f}, {predicted[1]:.2f}) 후 재판정")
        return "pan"

    def _battle_search_pan(self, win, st, tag, judge, now, reason):
        """목표를 못 찾았을 때 중앙에 시전하지 않고 카메라를 재판정/이동한 뒤
        재탐색합니다. (v4.0.0) 반환 "no_target" (이번 틱 시전 없음)."""
        st["battle_no_target"] = True
        st["battle_target_ratio"] = None
        pans = int(st.get("battle_search_pans", 0)) + 1
        st["battle_search_pans"] = pans
        st["battle_track_at"] = now + float(BATTLE_NO_TARGET_RECHECK_SEC)
        plan, method_used, how = [], "-", "재판정만"
        if judge and judge.get("viewport"):
            # 뷰포트가 맵 중앙에서 벗어나 있으면 중앙 쪽으로 되돌려 재탐색
            plan, _err, aligned, method_used = pan_viewport_to_map_center(
                win, judge, keep_cursor=True)
            how = "맵 중앙 정렬 완료" if aligned else "맵 중앙 쪽으로 카메라 이동"
            if aligned:
                plan = []
        if not plan and pans <= 8:
            # 뷰포트를 못 찾거나 이미 중앙이면 방향을 바꿔가며 짧게 이동해
            # 화면 밖 무리가 들어오는지 봅니다 (4방향 순환이라 제자리로 복귀).
            direction = ("right", "up", "left", "down")[(pans - 1) % 4]
            plan = [(direction, 0.15)]
            how = f"{direction} 방향으로 카메라 이동"
            method_used = "-"
            if activate_window(win):
                _ok, method_used = hold_battle_keys_timed(plan)
        if pans == 1 or pans % 8 == 0:
            log_event(tag, f"목표 없음 ({reason}) -> 중앙 시전 없이 {how} "
                           f"{'+'.join(f'{n} {t:.2f}초' for n, t in plan) or ''} "
                           f"(방식 {method_used}, 재탐색 {pans}회) 후 "
                           f"{float(BATTLE_NO_TARGET_RECHECK_SEC):.2f}초 뒤 재판정",
                      level="warning")
        return "no_target"

    def _battle_track_target(self, win, st, tag, fresh, now):
        """R·E 반복 중 주기적으로 미니맵을 재판정하고 HP 바를 확인합니다. (v3.1)

        - 목표 무리가 움직이면 미니맵 재판정으로 커서 위치를 갱신합니다.
        - 목표 주변 HP 바(빨강+흰 막대)가 살아 있으면 그대로 계속합니다.
        - HP 바를 본 뒤 연속 HP_DEAD_CONFIRM회 없어지면 다 죽은 것으로 보고
          다음 무리로 옮깁니다. 처음부터 HP 바를 못 찾으면 HP_NO_BAR_CONFIRM회
          뒤에 다음 무리/중앙으로 옮깁니다 (변환 오차로 한곳에 머무는 것 방지).
        - 이미 처리한 무리 위치 근처는 다시 고르지 않습니다.
        - v4.0.0: 가장자리(y<0.15, x>0.85 등)에 잘린 목표는 제외하지 않고
          그 방향으로 카메라를 옮겨 화면 안으로 들인 뒤 커서를 목표 위에
          둡니다. 목표를 못 찾으면 중앙에 시전하지 않고 카메라 재판정/이동
          후 재탐색합니다.
        반환: "target"(시전 가능) / "pan"(카메라 이동 직후, 이번 틱 시전 없음)
              / "no_target"(목표 없음, 시전 없음) / "retreat"
        """
        st["battle_track_at"] = now + float(TARGET_TRACK_INTERVAL)
        judge = judge_minimap_units(fresh)
        try:
            _full_hp = detect_hp_bars(fresh)
        except Exception:
            _full_hp = {"bars": []}
        targets, _screen, _mini = self._battle_all_targets(st, fresh, judge, hp_result=_full_hp)
        st["battle_targets"] = targets
        # v3.9.2 마나 소모 퇴각: 정보창 MP 바가 바닥이면 ESC x2
        if BATTLE_MANA_RETREAT:
            _mana = detect_mana_bar(fresh)
            if _mana is not None and _mana <= float(BATTLE_MANA_MIN_RATIO):
                st["battle_mana_low"] = int(st.get("battle_mana_low", 0)) + 1
                log_event(tag, f"마나 바닥 감지: MP 바 {_mana:.0%} "
                               f"({st['battle_mana_low']}/{int(BATTLE_MANA_CONFIRM)}회)")
                if st["battle_mana_low"] >= int(BATTLE_MANA_CONFIRM):
                    self._battle_fast_retreat(
                        win, st, tag,
                        f"마나 소모 퇴각: 1번 캐릭터 MP 바 {_mana:.0%}로 "
                        "스킬이 안 써져 퇴각합니다", force=True)
                    return "retreat"
            elif _mana is not None:
                st["battle_mana_low"] = 0
        # v4.0.6: 큰 전투의 마지막 잔몹 1마리만 남고 정체되면 조기 퇴각.
        # 다른 적 목표가 함께 남아 있으면 해당 부대를 먼저 처리하도록 퇴각 보류.
        try:
            _bars = _full_hp["bars"]
            _left_bars = len(_bars)
            _white_ratios = [
                b["white_px"] / max(1, b["red_px"] + b["white_px"]) for b in _bars]
        except Exception:
            _left_bars = None
            _white_ratios = None
        if _left_bars is not None:
            st["battle_peak_bars"] = max(int(st.get("battle_peak_bars", 0)), _left_bars)
            if st["battle_peak_bars"] >= int(BATTLE_EARLY_RETREAT_MIN_START_BARS):
                st["battle_initial_big"] = True
        _has_other_targets = len(targets) > 1
        _retreat, _low_since = early_retreat_decision(
            bool(st.get("battle_initial_big")) and not _has_other_targets,
            _left_bars, st.get("battle_low_since"), now,
            max_left=1, white_ratios=_white_ratios)
        if _low_since is not None and st.get("battle_low_since") is None:
            log_event(tag, f"남은 몬스터 HP 바 {_left_bars}개, 흰색 비율 "
                           f"{max(_white_ratios or [0]):.0%} (거의 안 맞음) -> "
                           f"{float(BATTLE_EARLY_RETREAT_WAIT_SEC):.0f}초 안에 안 죽으면 "
                           "조기 퇴각합니다")
        st["battle_low_since"] = _low_since
        if _retreat:
            self._battle_fast_retreat(
                win, st, tag,
                f"조기 퇴각: 큰 무리에서 거의 안 맞은 HP 바 {_left_bars}개"
                f"(흰색 {max(_white_ratios or [0]):.0%})만 남고 "
                f"{float(BATTLE_EARLY_RETREAT_WAIT_SEC):.0f}초간 안 죽음",
                force=True)
            return "retreat"
        current = st.get("battle_target_ratio")

        def _dist(a, b):
            return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5

        def _cluster_dist(a, b):
            return ((float(a[0]) - float(b[0])) ** 2 + (float(a[1]) - float(b[1])) ** 2) ** 0.5
        def _is_cluster(v):
            return v is not None and (abs(float(v[0])) > 2 or abs(float(v[1])) > 2)
        _roi = (judge or {}).get("roi") or (0, 0, 247, 0)
        _s = ((_roi[2] - _roi[0]) / 247.0) if len(_roi) >= 3 else 1.0
        _done_r = 18 * _s
        _lock_r = 30 * _s
        def _fresh_targets(exclude=None):
            out = []
            for t in targets:
                c = t.get("cluster")
                if exclude is not None:
                    if _is_cluster(exclude) and c and _cluster_dist(c, exclude) < _done_r:
                        continue
                    if not _is_cluster(exclude) and _dist(t["ratio"], exclude) < 0.08:
                        continue
                _done = False
                for d in st.get("battle_done_targets") or []:
                    if _is_cluster(d) and c and _cluster_dist(c, d) < _done_r:
                        _done = True; break
                    if not _is_cluster(d) and _dist(t["ratio"], d) < 0.07:
                        _done = True; break
                if _done:
                    continue
                out.append(t)
            return out

        # 현재 목표에 가장 가까운 무리 (움직였으면 위치 갱신용)
        nearest = None
        if targets and current is not None:
            nearest = min(targets, key=lambda t: _dist(t["ratio"], current))
            if _dist(nearest["ratio"], current) > 0.35:
                nearest = None  # 너무 멀면 같은 무리로 보지 않음
        # v4.0.0 가장자리 목표 우선: 현재 목표가 안쪽에 살아 있는 경우가
        # 아니면, 가장자리에 잘린 무리를 제외하지 말고 그 방향으로 카메라를
        # 옮깁니다. 현재 위치에서 멀어 nearest가 None이 된 경우(중앙 예측
        # 위치와 우상단 목표 거리 >0.35)도 여기서 잡습니다.
        _fresh_pool = _fresh_targets()
        _edge_pool = [t for t in _fresh_pool if battle_target_is_edge(t)]
        _inside_pool = [t for t in _fresh_pool if not battle_target_is_edge(t)]
        if _edge_pool and (battle_target_is_edge(nearest)
                           or not _inside_pool):
            if current is not None:
                _edge_target = min(_edge_pool,
                                   key=lambda t: _dist(t["ratio"], current))
            else:
                _edge_target = max(_edge_pool,
                                   key=lambda t: (t.get("bars", 0),
                                                  t.get("px", 0)))
            return self._battle_edge_pan(win, st, tag, _edge_target, now)
        if _inside_pool:
            st["battle_edge_pan_streak"] = 0
            st["battle_edge_pan_dir"] = ()
        hp_center = current or (nearest["ratio"] if nearest else None)
        if hp_center is None:
            # 목표가 없으면 남은 무리 중 가까운 것부터 다시 잡고, 그것도
            # 없으면 중앙 시전 없이 카메라 재판정/이동 후 재탐색합니다.
            if _fresh_pool:
                self._battle_set_target(win, st, tag, _fresh_pool[0],
                                        "재판정으로 새로 선택")
                return "target"
            return self._battle_search_pan(win, st, tag, judge, now,
                                           "재판정에서 목표 없음")
        # v3.9.0: R·E 중 뷰포트 중심-무리 중심 오차를 직접 재서 조금씩
        # 이동하고 바로 재측정합니다 (폐루프). 한 번 이동 상한 0.20초,
        # 재측정 0.05초 뒤라 스킬 반복을 오래 멈추지 않습니다.
        # 지형 모드에서는 미니맵 무리 좌표를 카메라 목표로 쓰지 않습니다.
        _vp_candidates = [t for t in (_mini or [])
                          if (judge or {}).get("mode") != "terrain"
                          and t.get("cluster")
                          and not any(_is_cluster(d) and _cluster_dist(t["cluster"], d) < _done_r
                                      for d in st.get("battle_done_targets") or [])]
        if not _vp_candidates and _mini:
            _vp_candidates = [t for t in _mini if t.get("cluster")]
        _vp_target = None
        if _vp_candidates and judge.get("viewport"):
            _locked = st.get("battle_vp_locked_target")
            if _locked:
                _near = min(_vp_candidates, key=lambda t: _cluster_dist(t["cluster"], _locked))
                if _cluster_dist(_near["cluster"], _locked) < _lock_r:
                    _vp_target = _near
                    st["battle_vp_locked_target"] = tuple(_near["cluster"])
                else:
                    st["battle_vp_locked_target"] = None
            if _vp_target is None:
                _vp_target = min(
                    _vp_candidates,
                    key=lambda t: sum(v * v for v in (viewport_align_error(judge, t["cluster"]) or (9, 9))))
        if _vp_target is not None:
            _plan, _err, _aligned = viewport_align_plan(
                judge, _vp_target["cluster"],
                gain=float(st.get("battle_vp_gain", VIEWPORT_ALIGN_GAIN)))
            st["battle_vp_gain"] = viewport_align_gain_next(
                st.get("battle_vp_prev_err"), _err,
                float(st.get("battle_vp_gain", VIEWPORT_ALIGN_GAIN)))
            st["battle_vp_prev_err"] = _err
            _prev_locked = st.get("battle_vp_locked_target")
            if _prev_locked and _cluster_dist(_vp_target["cluster"], _prev_locked) >= _lock_r:
                st["battle_vp_prev_err"] = None
                st["battle_vp_gain"] = float(VIEWPORT_ALIGN_GAIN)
            if not _aligned and _plan:
                st["battle_vp_locked_target"] = tuple(_vp_target["cluster"])
            if not _aligned and _plan and \
                    int(st.get("battle_pan_streak", 0)) >= int(VIEWPORT_ALIGN_TRIES):
                # 이동 횟수 소진: 잠금만 해제, 미도달 부대는 완료로 기록하지 않음
                st["battle_vp_locked_target"] = None
                st["battle_vp_prev_err"] = None
                st["battle_vp_gain"] = float(VIEWPORT_ALIGN_GAIN)
                st["battle_pan_streak"] = 0
            if not _aligned and _plan and \
                    int(st.get("battle_pan_streak", 0)) < int(VIEWPORT_ALIGN_TRIES):
                st["battle_pan_streak"] = int(st.get("battle_pan_streak", 0)) + 1
                _hint = nearest["ratio"] if nearest else _vp_target.get("ratio")
                _plan, _err, _a, _m = pan_viewport_to_cluster(
                    win, judge, _vp_target["cluster"],
                    gain=float(st.get("battle_vp_gain", VIEWPORT_ALIGN_GAIN)),
                    ratio_hint=_hint)
                st["battle_pan_dir"] = tuple(n for n, _t in _plan)
                # v4.0.0: 이동 뒤 커서/목표는 중앙 고정이 아니라 예측 목표 위치
                st["battle_target_ratio"] = (
                    predicted_ratio_after_pan(
                        _hint, _plan,
                        speed=(float(VIEWPORT_PAN_SPEED[0]),
                               float(VIEWPORT_PAN_SPEED[1]) * 0.80))
                    if _hint else current)
                st["battle_no_target"] = st["battle_target_ratio"] is None
                st["battle_hp_low"] = 0
                st["battle_track_at"] = now + float(VIEWPORT_ALIGN_WAIT)
                log_event(tag, f"R·E 중 뷰포트 오차 ({_err[0]:+.2f}, {_err[1]:+.2f}) "
                               f"-> 카메라 이동 {'+'.join(f'{n} {t:.2f}초' for n, t in _plan)} "
                               f"(방식 {_m}, 연속 {st['battle_pan_streak']}/"
                               f"{int(VIEWPORT_ALIGN_TRIES)}회) 후 재측정")
                return "pan"
            if _aligned:
                st["battle_pan_streak"] = 0
                st["battle_vp_locked_target"] = None
                st["battle_vp_prev_err"] = None
                st["battle_vp_gain"] = float(VIEWPORT_ALIGN_GAIN)
        elif nearest is not None and target_off_center(nearest["ratio"]) and \
                int(st.get("battle_pan_streak", 0)) < int(BATTLE_PAN_STREAK_MAX):
            # 뷰포트를 못 찾은 경우에만 예전 본화면 비율 방식 폴백
            st["battle_pan_streak"] = int(st.get("battle_pan_streak", 0)) + 1
            plan, hold, _m = pan_camera_to_target(win, nearest["ratio"])
            st["battle_pan_dir"] = tuple(n for n, _t in plan)
            st["battle_target_ratio"] = predicted_ratio_after_pan(
                nearest["ratio"], plan)
            st["battle_no_target"] = False
            st["battle_hp_low"] = 0
            st["battle_track_at"] = now + float(VIEWPORT_ALIGN_WAIT)
            log_event(tag, f"R·E 중 목표 ({nearest['ratio'][0]:.2f}, "
                           f"{nearest['ratio'][1]:.2f})가 중앙에서 벗어남 -> "
                           f"카메라 이동 {'+'.join(f'{n} {t:.2f}초' for n, t in plan)} "
                           f"(방식 {_m}, 연속 {st['battle_pan_streak']}/"
                           f"{int(BATTLE_PAN_STREAK_MAX)}회)")
            return "pan"
        if nearest is not None and not target_off_center(nearest["ratio"]):
            st["battle_pan_streak"] = 0
        hp = detect_hp_bars(fresh, center_ratio=hp_center)
        if hp["alive"]:
            st["battle_target_seen_alive"] = True
            st["battle_hp_low"] = 0
            st["battle_no_target"] = False
            st["battle_search_pans"] = 0
            if nearest is not None:
                # 무리가 움직였을 수 있어 커서를 최신 위치로 갱신합니다.
                st["battle_target_ratio"] = nearest["ratio"]
                move_cursor_to_ratio(win, nearest["ratio"])
            elif st.get("battle_target_ratio") is None:
                st["battle_target_ratio"] = hp_center
                move_cursor_to_ratio(win, hp_center)
            return "target"
        st["battle_hp_low"] = int(st.get("battle_hp_low", 0)) + 1
        seen = bool(st.get("battle_target_seen_alive"))
        limit = int(HP_DEAD_CONFIRM) if seen else int(HP_NO_BAR_CONFIRM)
        if st["battle_hp_low"] < limit:
            if st.get("battle_target_ratio") is None:
                st["battle_target_ratio"] = hp_center
            return "target"  # 오검출로 너무 빨리 넘어가지 않게 연속 확인
        # 이 무리는 끝난 것으로 보고 다음 무리로 이동
        old = (st.get("battle_vp_locked_target")
               or (nearest.get("cluster") if nearest else None) or hp_center)
        st["battle_vp_locked_target"] = None
        st.setdefault("battle_done_targets", []).append(tuple(old))
        reason = ("HP 바 소멸 확인 (다 죽음)" if seen
                  else "HP 바를 찾지 못함 (변환/색 보정 필요할 수 있음)")
        log_event(tag, f"목표 무리 종료: {reason}, 연속 {st['battle_hp_low']}회 확인 "
                       f"(빨강 {hp['red_px']}px, 흰 막대 {hp['white_px']}px)",
                  level="info" if seen else "warning")
        pool = _fresh_targets(exclude=old)
        if not pool and targets:
            # 남은 무리가 전부 처리한 위치 근처면 기록을 비우고 다시 고릅니다.
            # (HP 바 검출 실패로 무리를 건너뛴 경우 전투가 끝나기 전까지 계속 시도)
            st["battle_done_targets"] = [old]
            pool = _fresh_targets(exclude=old)
        # v3.9.0: 다음 부대도 뷰포트 오차가 가장 작은 무리부터, 오차를
        # 재서 한 번 이동(상한 0.20초)한 뒤 바로 재측정합니다.
        if pool:
            _cx, _cy = (float(v) for v in BATTLE_CURSOR_RATIO)
            pool = sorted(pool, key=lambda t: (t["ratio"][0] - _cx) ** 2
                          + (t["ratio"][1] - _cy) ** 2)
        _next_vp = None
        if pool and judge.get("viewport"):
            _with_cluster = [t for t in pool if t.get("cluster")]
            if _with_cluster:
                _next_vp = min(
                    _with_cluster,
                    key=lambda t: sum(
                        v * v for v in (viewport_align_error(
                            judge, t["cluster"]) or (9, 9))))
        _next_plan, _next_err, _next_aligned = ([], None, True)
        if _next_vp is not None:
            _next_plan, _next_err, _next_aligned = viewport_align_plan(
                judge, _next_vp["cluster"],
                gain=float(st.get("battle_vp_gain", VIEWPORT_ALIGN_GAIN)))
        _next_edge = [t for t in pool if battle_target_is_edge(t)]
        if _next_edge and not [t for t in pool
                               if not battle_target_is_edge(t)]:
            # 다음 무리가 가장자리에만 있으면 그 방향으로 카메라 이동
            st["battle_target_seen_alive"] = False
            return self._battle_edge_pan(win, st, tag, _next_edge[0],
                                         time.time())
        if _next_vp is not None and not _next_aligned and _next_plan:
            st["battle_vp_locked_target"] = tuple(_next_vp["cluster"])
            st["battle_vp_prev_err"] = None
            st["battle_vp_gain"] = float(VIEWPORT_ALIGN_GAIN)
            _plan, _err, _a, _m = pan_viewport_to_cluster(
                win, judge, _next_vp["cluster"],
                gain=float(st.get("battle_vp_gain", VIEWPORT_ALIGN_GAIN)),
                ratio_hint=_next_vp.get("ratio"))
            st["battle_vp_prev_err"] = _err
            st["battle_pan_dir"] = tuple(n for n, _t in _plan)
            st["battle_pan_streak"] = 1
            st["battle_target_ratio"] = predicted_ratio_after_pan(
                _next_vp.get("ratio"), _plan,
                speed=(float(VIEWPORT_PAN_SPEED[0]),
                       float(VIEWPORT_PAN_SPEED[1]) * 0.80))
            st["battle_no_target"] = st["battle_target_ratio"] is None
            st["battle_target_seen_alive"] = False
            st["battle_hp_low"] = 0
            st["battle_track_at"] = time.time() + float(VIEWPORT_ALIGN_WAIT)
            log_event(tag, f"다음 무리 뷰포트 오차 ({_err[0]:+.2f}, {_err[1]:+.2f}) "
                           f"-> 카메라 이동 {'+'.join(f'{n} {t:.2f}초' for n, t in _plan)} "
                           f"(방식 {_m}) 후 재측정")
            return "pan"
        elif pool and _next_vp is None and target_off_center(pool[0]["ratio"]):
            plan, hold, method_used = pan_camera_to_target(
                win, pool[0]["ratio"])
            st["battle_pan_dir"] = tuple(n for n, _t in plan)
            st["battle_pan_streak"] = 1
            st["battle_target_ratio"] = predicted_ratio_after_pan(
                pool[0]["ratio"], plan)
            st["battle_no_target"] = False
            st["battle_target_seen_alive"] = False
            st["battle_hp_low"] = 0
            st["battle_track_at"] = time.time() + float(VIEWPORT_ALIGN_WAIT)
            log_event(tag, f"다음 무리 (비율 "
                           f"{pool[0]['ratio'][0]:.2f}, {pool[0]['ratio'][1]:.2f})가 "
                           f"중앙에서 벗어남 -> 카메라 이동 "
                           f"{'+'.join(f'{n} {t:.2f}초' for n, t in plan)} "
                           f"(방식 {method_used}) 후 재판정")
            return "pan"
        elif pool:
            self._battle_set_target(win, st, tag, pool[0], "다음 무리로 이동")
            return "target"
        elif seen and not targets and not _full_hp.get("bars"):
            # 다 죽은 것 확인 + 남은 무리/HP바 없음 = 전투 종료. v4.0.0
            # 교차검증: 전투 종료 감지 시 ESC를 누르지 않고 필드 복귀를
            # 기다립니다 (ESC 2회는 강제/조기 퇴각만). HP바가 남아 있으면
            # 전멸이 아니라 목표를 못 잡은 것이므로 아래 재탐색으로 갑니다.
            st["battle_no_target"] = True
            st["battle_target_ratio"] = None
            st["battle_track_at"] = time.time() + 0.25
            log_event(tag, "몬스터 전멸 확인 -> ESC 없이 필드 복귀 대기")
            return "wait_field"
        else:
            return self._battle_search_pan(
                win, st, tag, judge, time.time(),
                "남은 무리 없음" if not _full_hp.get("bars")
                else "HP바는 있으나 목표 무리 없음")

    def _battle_fast_retreat(self, win, st, tag, reason, force=False):
        """강제/조기 퇴각(force=True)일 때만 ESC를 두 번 눌러 나갑니다. (v4.0.0)
        전투 종료 화면 감지/전멸 확인에서는 ESC를 누르지 않고 필드 복귀를
        기다립니다. 첫 ESC 전에도 필드인지 확인해, 이미 필드면 보내지
        않습니다 (메뉴 오작동 방지). 전투당 한 번만 실행합니다."""
        if not force:
            log_event(tag, f"{reason} -> ESC 없이 필드 복귀 대기")
            return False
        if st.get("battle_retreat_done"):
            return False
        if not activate_window(win):
            log_event(tag, "빠른 퇴각 실패: 창 활성화가 안 돼 ESC를 보내지 않았습니다.",
                      level="warning")
            return False
        # 첫 ESC 전 필드 확인: 이미 필드면 ESC 금지, 확인이 안 되면 보내지 않음
        try:
            _f, _l, _t = grab(win)
            if not is_battle_frame(_f, True):
                st["battle_retreat_done"] = True
                st["battle_phase"] = "retreat"
                log_event(tag, f"{reason} -> 이미 필드라 ESC 없이 복귀 대기")
                return False
        except Exception:
            log_event(tag, "빠른 퇴각 보류: 첫 ESC 전 화면 확인 실패, ESC를 보내지 않았습니다.",
                      level="warning")
            return False
        st["battle_retreat_done"] = True
        sent = 0
        method_used = ""
        for i in range(max(1, int(BATTLE_RETREAT_COUNT))):
            if i:
                time.sleep(float(BATTLE_RETREAT_GAP))
                # 이미 필드로 나갔으면 ESC를 더 보내지 않음 (메뉴 오작동 방지)
                try:
                    _f, _l, _t = grab(win)
                    if not is_battle_frame(_f, True):
                        break
                except Exception:
                    break
            ok, method_used = send_battle_key(str(BATTLE_RETREAT_KEY), hold=0.08)
            if ok:
                sent += 1
        log_event(tag, f"강제/조기 퇴각 ({reason}) -> "
                       f"{str(BATTLE_RETREAT_KEY).upper()} x{sent} 입력 "
                       f"(방식 {method_used})")
        st["battle_phase"] = "retreat"
        return sent > 0

    def battle_tick(self, idx, win, st, tag, frame, ratio):
        """전투 중 매 사이클 한 번씩 부릅니다. (v3.0 전투 모드 상태머신)
        wait_judge(미니맵 판정) -> open(처음 순서 + 1번 부대) -> repeat(E·R 반복).
        키를 누르기 전마다 새로 캡처해 전투 화면인지 다시 확인하고, 필드로
        돌아왔으면 키를 보내지 않습니다. 운영자 팝업·영혼석 감지는 step() 앞부분에서
        이미 처리되므로 전투 중에도 그대로 동작합니다."""
        phase = st.get("battle_phase")
        if not BATTLE_MODE or phase is None:
            self.wstat(idx, "전투 중", ORANGE, f"검정 {ratio:.0%}")
            return
        now = time.time()
        units = st.get("battle_units")
        units_txt = f"{units}부대" if units is not None else "판정 전"
        if phase != "timeout" and now - st["battle_started_at"] > float(BATTLE_MAX_TIME):
            st["battle_phase"] = "timeout"
            log_event(tag, f"전투 모드 안전 상한 {float(BATTLE_MAX_TIME):.0f}초 도달 -> 키 입력 중단, "
                           "필드 복귀까지 대기합니다. 전투가 안 끝나면 직접 확인해 주세요.",
                      level="warning")
            self.beep()
            phase = "timeout"
        if phase == "retreat":
            self.wstat(idx, "빠른 퇴각 · 필드 복귀 대기", ORANGE,
                       f"{units_txt} · 검정 {ratio:.0%}")
            return
        if phase == "timeout":
            self.wstat(idx, "전투 모드 상한 도달", RED, f"{units_txt} · 검정 {ratio:.0%}")
            return
        if phase == "wait_judge":
            if now < st["battle_judge_at"]:
                self.wstat(idx, "전투 중 · 판정 대기", ORANGE, f"검정 {ratio:.0%}")
                return
            judge = judge_minimap_units(frame)
            # v4.0.1 오프닝 지연 단축: 맵 중앙 이동 재판정에서는 뷰포트만
            # 다시 재면 됩니다. 부대 수·순서·목표는 첫 판정 값을 유지하고
            # 전체 HP바 탐지/디버그 이미지 저장을 반복하지 않습니다.
            _center_retry = bool(st.get("battle_center_pan_tries")
                                 and st.get("battle_seq")
                                 and st.get("battle_units") is not None)
            if _center_retry:
                targets = list(st.get("battle_targets") or [])
                screen_t, mini_t = targets, []
                units = st.get("battle_units")
            else:
                targets, screen_t, mini_t = self._battle_all_targets(st, frame, judge)
                units = judge["units"]
            if judge.get("mode") == "terrain":
                # 지형 모드에서도 색/군집 검증을 통과한 미니맵 무리가 있으면
                # 미니맵 부대 수와 위치를 우선 사용합니다. 검증 무리가 없을 때만
                # 본화면 HP바 무리 수로 폴백합니다.
                units = (len(judge.get("clusters") or [])
                         if judge.get("clusters") else len(screen_t))
            if units < 1 and targets:
                # 미니맵 실패 시 본화면 무리 수로 부대 수를 대신 판정
                # (아군 중심 HP바는 merge에서 제외되므로 targets 기준)
                units = len(targets)
            if not _center_retry:
                units = stable_unit_count(st, units)
            # v4.0.1: 카메라 이동 뒤 지형이 화면을 채우면 검정 비율만으로
            # 필드처럼 보입니다(diag17 21:23:31/35). 뷰포트와 목표가 함께
            # 보이면 전투 증거로 보고 종료 확정 타이머를 리셋합니다. 반대로
            # 검정도 낮고 뷰포트/목표도 없으면 오프닝하지 않고 종료 확정
            # 시간까지 재판정만 합니다.
            _battle_evidence = bool(judge.get("viewport") and targets)
            if _battle_evidence:
                st["battle_field_since"] = 0.0
                st["battle_field_gauge"] = False
                st["hits"] = 3
            elif not is_battle_frame(frame, True):
                st["battle_judge_at"] = now + 0.08
                self.wstat(idx, "전투 종료 확인 중", ORANGE,
                           f"검정 {ratio:.0%} · 뷰포트/목표 없음")
                return
            seq, label = battle_sequence_for(units)
            if judge.get("mode") == "terrain":
                label = f"지형 미니맵, 본화면 HP바 무리 {len(screen_t)}개로 판정 ({label})"
            elif judge["units"] < 1 and targets:
                label = f"미니맵 실패, 본화면 무리 {len(targets)}개로 판정 ({label})"
            st["battle_units"] = units
            if not _center_retry:
                try:
                    _init_bars = len(detect_hp_bars(frame)["bars"])
                except Exception:
                    _init_bars = 0
                st["battle_peak_bars"] = max(int(st.get("battle_peak_bars", 0)), _init_bars)
                st["battle_initial_big"] = bool(
                    units >= int(BATTLE_EARLY_RETREAT_MIN_START_UNITS)
                    or st["battle_peak_bars"] >= int(BATTLE_EARLY_RETREAT_MIN_START_BARS))
                st["battle_targets"] = targets
                st["battle_seq"] = list(seq)  # v3.8.9 부대 키(1)는 순서 안에 포함
                st["battle_step"] = 0
                _ev = battle_evidence(frame, True, judge)
                log_event(tag, f"전투 판정: {label} (검정 {_ev['black']:.0%}, 게이지 {_ev['gauge']}, "
                               f"미니맵 상대 점 {judge['enemy_px']}px, "
                               f"무리 {len(judge['clusters'])}개, 본화면 목표 {len(screen_t)}개, "
                               f"HP바 {_ev['hp_bars']}개) -> "
                               f"{' -> '.join(k.upper() for k in st['battle_seq'])} -> "
                               f"{'/'.join(k.upper() for k in BATTLE_REPEAT_KEYS)} 반복",
                          level="info" if units >= 1 else "warning")
                for t in targets[:4]:
                    log_event(tag, f"  목표 후보: 비율 ({t['ratio'][0]:.2f}, "
                                   f"{t['ratio'][1]:.2f}), 근거 {t['method']}")
                # v3.7.5: 전투 시작 판정 이미지를 자동 저장 (진단 zip 포함용).
                # v4.0.1: 맵 중앙 재판정마다 저장하면 오프닝이 늦어져 첫 판정만 저장.
                save_battle_debug(frame, judge, targets, reason="전투 시작 판정")
            if not targets and st.get("battle_judge_tries", 0) < int(BATTLE_JUDGE_RETRIES):
                # 목표가 없으면 제자리에 스킬을 쓰지 않고 잠시 뒤 재판정
                st["battle_judge_tries"] = int(st.get("battle_judge_tries", 0)) + 1
                st["battle_judge_at"] = now + 0.08
                st["battle_units"] = None
                log_event(tag, f"목표 무리를 못 찾아 처음 순서를 미룹니다 "
                               f"({st['battle_judge_tries']}/{int(BATTLE_JUDGE_RETRIES)}회, "
                               "0.08초 뒤 재판정)", level="warning")
                self.wstat(idx, "전투 중 · 목표 재판정", ORANGE,
                           f"검정 {ratio:.0%}")
                return
            # v3.9.1 기본 틀 복원: 오프닝 전에는 몬스터가 아니라 맵 중앙으로
            # 카메라를 옮깁니다. 미니맵 뷰포트(흰 사각형) 중심과 마름모 중앙의
            # 오차를 재서 방향키로 이동하고, 허용범위 안이 될 때까지 재판정하며
            # 반복한 뒤에야 오프닝(F1/1/Q/E)으로 넘어갑니다 (기본 틀 우선).
            # 오차가 작으면 체크+이동 0.25초 안에 끝나고, 크면 방향키 속도
            # (실측 약 0.72뷰포트/초)만큼 더 걸립니다. 몬스터 무리 정렬은
            # E·R 반복 단계(_battle_track_target)에서만 합니다. v3.9.0은 이
            # 자리에서 몬스터 무리로 정렬해 기본 틀과 어긋났습니다.
            if targets:
                # E·R 첫 목표는 맵 중앙에 가까운 무리부터 (오프닝 뒤 바로 잡기 쉽게)
                _mc = map_center_point(judge)
                _roi = judge.get("roi") or (0, 0, 1, 1)
                _rw = max(1.0, float(_roi[2] - _roi[0]))
                _rh = max(1.0, float(_roi[3] - _roi[1]))

                def _center_dist(t):
                    c = t.get("cluster")
                    if c and _mc:
                        return ((float(c[0]) - _mc[0]) / _rw) ** 2 \
                            + ((float(c[1]) - _mc[1]) / _rh) ** 2
                    _cx, _cy = (float(v) for v in BATTLE_CURSOR_RATIO)
                    return (t["ratio"][0] - _cx) ** 2 + (t["ratio"][1] - _cy) ** 2

                targets = sorted(targets, key=_center_dist)
                st["battle_targets"] = targets
            if judge.get("viewport"):
                _t0 = time.time()
                _c_gain = float(st.get("map_center_gain", VIEWPORT_ALIGN_GAIN))
                _plan, _err, _aligned, _m = pan_viewport_to_map_center(win, judge, gain=_c_gain)
                st["map_center_gain"] = viewport_align_gain_next(
                    st.get("map_center_prev_err"), _err, _c_gain)
                st["map_center_prev_err"] = _err
                st["battle_center_panned"] = True
                st["battle_pan_dir"] = tuple(n for n, _t in _plan)
                st["battle_pan_streak"] = 0
                if _aligned:
                    log_event(tag, f"맵 중앙 정렬 완료: 뷰포트-맵중앙 오차 "
                                   f"({_err[0]:+.2f}, {_err[1]:+.2f}) 허용범위 안 "
                                   "-> 바로 오프닝")
                else:
                    st["battle_center_pan_tries"] = int(
                        st.get("battle_center_pan_tries", 0)) + 1
                    log_event(tag, f"맵 중앙으로 카메라 이동: 뷰포트-맵중앙 오차 "
                                   f"({_err[0]:+.2f}, {_err[1]:+.2f}) -> "
                                   f"{'+'.join(f'{n} {t:.2f}초' for n, t in _plan)} "
                                   f"(방식 {_m}, 이동 {time.time() - _t0:.2f}초, "
                                   f"{st['battle_center_pan_tries']}/"
                                   f"{int(VIEWPORT_ALIGN_TRIES)}회) 후 재판정")
                    self.wstat(idx, "전투 중 · 맵 중앙으로 이동", ORANGE,
                               f"검정 {ratio:.0%}")
                    if st["battle_center_pan_tries"] < int(VIEWPORT_ALIGN_TRIES):
                        # 아직 맵 중앙이 아니면 오프닝하지 않고 재판정해 마저 이동.
                        # v4.0.1: 부대 수/순서는 유지하고 뷰포트만 짧게 재판정.
                        st["battle_judge_at"] = time.time() + float(BATTLE_CENTER_PAN_WAIT)
                        return
                    log_event(tag, "맵 중앙 이동 상한 도달 -> 그대로 오프닝합니다",
                              level="warning")
            else:
                # 뷰포트를 못 찾으면 현재 카메라 위치를 알 수 없어 맵 중앙
                # 이동을 계산할 수 없습니다. 틀은 유지하고 중앙 커서로 오프닝만
                # 하며, 몬스터 정렬은 E·R 반복에서 뷰포트가 잡힐 때 합니다.
                log_event(tag, "미니맵 뷰포트를 못 찾아 맵 중앙 이동 없이 "
                               "오프닝합니다 (E·R 반복에서 정렬 재시도)",
                          level="warning")
            if not activate_window(win):
                log_event(tag, "전투 모드: 창 활성화 실패, 0.25초 뒤 다시 시도합니다.", level="warning")
                st["battle_judge_at"] = now + 0.25
                return
            # 오프닝은 맵 중앙 커서로. 목표 무리는 R/E 반복부터 추적합니다.
            st["battle_target_ratio"] = None
            cx, cy = move_cursor_to_battle_center(win)
            log_event(tag, f"맵 중앙 ({cx}, {cy})에서 처음 순서 시전")
            st["battle_vp_prev_err"] = None
            st["battle_vp_gain"] = float(VIEWPORT_ALIGN_GAIN)
            st["battle_phase"] = "open"
            st["battle_next_at"] = time.time()
            self.wstat(idx, "전투 중", ORANGE, f"{units}부대 · 처음 순서 · 검정 {ratio:.0%}")
            # v4.0.1: 다음 엔진 주기(탐색 간격+캡처)를 기다리지 않고 같은
            # 호출에서 첫 오프닝 키까지 보냅니다.
            self.battle_tick(idx, win, st, tag, frame, ratio)
            return
        # open / repeat: 예정 시각이 됐을 때만 키 하나를 보냅니다.
        phase_txt = "처음 순서" if phase == "open" else "R·E 반복"
        if now < st["battle_next_at"]:
            self.wstat(idx, "전투 중", ORANGE, f"{units_txt} · {phase_txt} · 검정 {ratio:.0%}")
            return
        # 키를 누르기 직전에 새로 캡처해 전투 화면인지 재확인 (필드 복귀면 보내지 않음)
        fresh = frame
        try:
            fresh, _l, _t = grab(win)
            _fresh_battle = is_battle_frame(fresh, True)
            if not _fresh_battle:
                # v4.0.1: 검정 비율만 낮고 미니맵 뷰포트+목표가 남아 있으면
                # 카메라 이동 뒤 지형이 화면을 채운 전투 화면입니다. 종료로
                # 보지 않고 오프닝/반복을 이어갑니다(diag17 오프닝 전 완료 오판).
                try:
                    _fresh_judge = judge_minimap_units(fresh)
                    _fresh_battle = bool(_fresh_judge.get("viewport")
                                         and (st.get("battle_targets")
                                              or _fresh_judge.get("clusters")))
                except Exception:
                    _fresh_battle = False
                if _fresh_battle:
                    st["battle_field_since"] = 0.0
                    st["battle_field_gauge"] = False
                    st["hits"] = 3
            if not _fresh_battle:
                # v4.0.0 교차검증: 전투 종료 화면 감지 시 ESC 금지.
                # 키를 보내지 않고 필드 복귀를 기다리며 재판정합니다.
                if time.time() - st.get("battle_last_warn", 0.0) > 5:
                    log_event(tag, "전투 종료 화면 감지 -> ESC 없이 필드 복귀 대기")
                    st["battle_last_warn"] = time.time()
                st["battle_next_at"] = now + 0.25
                self.wstat(idx, "전투 종료 감지 · 필드 복귀 대기", ORANGE,
                           f"{units_txt} · 키 입력 중단")
                return
        except Exception:
            pass
        # v3.7.9: 키를 보내기 직전 매번 창 활성화와 커서 위치를 다시 맞춥니다.
        # (도우미 창이 앞으로 오거나 커서가 밀리면 키가 엉뚱한 곳으로 갑니다.)
        if not activate_window(win):
            if now - st.get("battle_last_warn", 0.0) > 5:
                log_event(tag, "전투 모드: 창 활성화 실패, 키를 보내지 않고 0.25초 뒤 재시도합니다.",
                          level="warning")
                st["battle_last_warn"] = now
            st["battle_next_at"] = now + 0.25
            return
        if st.get("battle_target_ratio"):
            move_cursor_to_ratio(win, st["battle_target_ratio"])
        elif phase == "open":
            # 오프닝만 맵 중앙 커서 (기본 틀). E·R 반복에서는 목표가 없을 때
            # 커서를 중앙으로 옮기지 않습니다 (v4.0.0).
            move_cursor_to_battle_center(win)
        if phase == "open":
            if not st.get("battle_seq") or int(st.get("battle_step", 0)) >= len(st["battle_seq"]):
                st["battle_phase"] = "repeat"
                st["battle_next_at"] = now
                return
            key = st["battle_seq"][st["battle_step"]]
            ok, method_used = send_battle_key(key)
            log_event(tag, f"전투 키 '{key.upper()}' 입력 (방식 {method_used})" if ok
                      else f"전투 키 '{key.upper()}' 입력 실패 (방식 {method_used})",
                      level="info" if ok else "warning")
            st["battle_step"] += 1
            if st["battle_step"] >= len(st["battle_seq"]):
                st["battle_phase"] = "repeat"
                st["battle_repeat_idx"] = 0
                _after_opening = (float(BATTLE_REPEAT_INTERVAL)
                                  + (float(BATTLE_Q_DEBUFF_DELAY)
                                     if str(key).lower() == "q" else 0.0))
                st["battle_next_at"] = now + _after_opening
                st["battle_track_at"] = now + min(0.30, float(TARGET_TRACK_INTERVAL))
                # v3.1: E·R 반복부터는 최신 화면으로 목표를 다시 잡아 커서를 옮깁니다.
                try:
                    _cur_f, _l, _t = grab(win)
                    _cur_j = judge_minimap_units(_cur_f)
                    targets, _, _ = self._battle_all_targets(st, _cur_f, _cur_j)
                    if targets:
                        st["battle_targets"] = targets
                    else:
                        targets = st.get("battle_targets") or []
                except Exception:
                    targets = st.get("battle_targets") or []
                _inside = [t for t in targets if not battle_target_needs_pan(t)]
                if _inside:
                    targets = _inside + [t for t in targets if t not in _inside]
                if st.get("battle_target_ratio"):
                    log_event(tag, "R·E 반복 목표 유지: 비율 "
                                   f"({st['battle_target_ratio'][0]:.2f}, "
                                   f"{st['battle_target_ratio'][1]:.2f})")
                else:
                    self._battle_set_target(win, st, tag,
                                            targets[0] if targets else None,
                                            "R·E 반복 첫 목표")
                # v4.0.0: 첫 목표가 가장자리이거나 없으면 E·R을 먼저 쓰지
                # 않고 바로 재판정해 카메라 이동/재탐색부터 합니다.
                if st.get("battle_no_target") or not targets or \
                        battle_target_is_edge(targets[0]):
                    st["battle_track_at"] = now
                log_event(tag, f"R·E 반복 시작 (간격 {float(BATTLE_REPEAT_INTERVAL):.2f}초, "
                               "목표 무리 위에서 시전, 전투가 끝나면 자동으로 멈춥니다)")
            else:
                _key_gap = (float(BATTLE_Q_DEBUFF_DELAY)
                            if str(key).lower() == "q"
                            else float(BATTLE_OPEN_KEY_GAP))
                st["battle_next_at"] = now + _key_gap
        else:  # repeat
            # v3.1: 추적 주기가 됐으면 미니맵 재판정 + HP 바 확인으로
            # 커서를 목표 무리 최신 위치로 옮긴 뒤 키를 보냅니다.
            # v4.0.0: 카메라를 막 옮겼거나("pan") 목표가 없으면("no_target")
            # 이번 틱에는 E·R을 보내지 않습니다. 중앙 고정 시전 금지.
            _track_result = None
            if now >= float(st.get("battle_track_at", 0.0)):
                try:
                    _track_result = self._battle_track_target(
                        win, st, tag, fresh, now)
                except Exception:
                    traceback.print_exc()
                    st["battle_track_at"] = now + float(
                        BATTLE_NO_TARGET_RECHECK_SEC)
                    if not st.get("battle_target_ratio"):
                        st["battle_no_target"] = True
            if (_track_result in ("pan", "no_target", "retreat", "wait_field")
                    or st.get("battle_no_target")
                    or not st.get("battle_target_ratio")):
                st["battle_next_at"] = max(
                    now + 0.05,
                    min(float(st.get("battle_track_at", now + 0.25)),
                        now + float(BATTLE_NO_TARGET_RECHECK_SEC)))
                self.wstat(idx, "전투 중 · 목표 재판정/카메라 이동", ORANGE,
                           f"{units_txt} · {phase_txt} · 검정 {ratio:.0%}")
                return
            move_cursor_to_ratio(win, st["battle_target_ratio"])
            keys = tuple(BATTLE_REPEAT_KEYS) or ("r", "e")
            key = keys[st["battle_repeat_idx"] % len(keys)]
            ok, method_used = send_battle_key(key)
            st["battle_key_method"] = method_used
            if not ok and now - st.get("battle_last_warn", 0.0) > 5:
                log_event(tag, f"전투 키 '{key.upper()}' 입력 실패 (관리자 권한 확인)",
                          level="warning")
                st["battle_last_warn"] = now
            st["battle_repeat_idx"] += 1
            if st["battle_repeat_idx"] % 40 == 0:  # 로그가 넘치지 않게 40회마다만
                log_event(tag, f"R·E 반복 중 ({st['battle_repeat_idx']}회, "
                               f"{now - st['battle_started_at']:.0f}초 경과, "
                               f"방식 {st.get('battle_key_method', '-')})")
            st["battle_next_at"] = now + float(BATTLE_REPEAT_INTERVAL)
        self.wstat(idx, "전투 중", ORANGE, f"{units_txt} · {phase_txt} · 검정 {ratio:.0%}")

    def step(self, idx, win, st):
        tag = f"#{idx + 1}"
        # v3.5: 이 창 프로필을 적용한 뒤 처리한다. 엔진은 단일 스레드라
        # 창을 순서대로 처리하므로 키 입력이 창끼리 섞이지 않는다.
        pname = apply_profile(idx)
        st["profile"] = pname
        frame, left, top = grab(win)

        # 선조의 영혼석(조선) 획득 감지: 전투 화면 상단 중앙부에 뜨는 아이콘을 찾습니다.
        # 전투 판단보다 먼저 확인하므로 전투 중에도 매 사이클 검사합니다.
        # (v2.3: 전투 중 조기 반환보다 앞에 있어 전투 중에도 매 사이클 검사합니다.
        #  획득창이 짧게 뜨고 4개 창을 돌면 창당 간격이 길어져, 연속 2회만 고집하면
        #  놓치기 쉽습니다. 유사도가 ITEM_HIGH_SCORE(기본 0.90) 이상이면 1회만으로
        #  바로 인정하고, 그 아래는 예전처럼 연속 2회 필요합니다.)
        if self.item_templates:
            found, best_score, _best_loc = detect_item(frame, self.item_templates, win=win)
            st["item_best"] = best_score
            if found:
                if best_score >= ITEM_HIGH_SCORE:
                    st["item_hits"] = 3  # 확실하면 1회만으로 바로 인정
                else:
                    st["item_hits"] = min(st["item_hits"] + 1, 3)
            else:
                st["item_hits"] = max(st["item_hits"] - 1, 0)
            if not st["item_seen"] and st["item_hits"] >= 2:
                st["item_seen"] = True
                self.item_events += 1
                self.item_total += ITEM_PER_DROP
                st["item_total"] = st.get("item_total", 0) + ITEM_PER_DROP
                # 개수는 추정치입니다. 획득창이 뜰 때마다 ITEM_PER_DROP을 더할 뿐,
                # 아이콘 오른쪽 아래 숫자를 직접 읽는 OCR은 아직 안 했습니다.
                log_event(tag, f"선조의 영혼석 획득 (+{ITEM_PER_DROP}개, 추정치) 이 창 누적 {st['item_total']}개 / 전체 {self.item_total}개")
                ui_q.put(("item", self.item_total, self.item_events))
            elif st["item_seen"] and st["item_hits"] == 0:
                st["item_seen"] = False

        # 검증 팝업(마패 인증/보안문자 등): 뜨면 모든 창을 멈추고 즉시 알림.
        # 자동 해결은 하지 않습니다. 해결은 직접 하셔야 합니다.
        alert_result = self._update_alert_state(idx, st, frame)
        if alert_result:
            return alert_result

        # 전투 화면: 보이는 즉시 이 창의 모든 동작을 건너뜀
        ratio = black_ratio(frame)
        _pending = time.time() < st.get("pending_battle_until", 0.0)
        _battle_like = is_battle_frame(frame, st.get("in_battle"), pending=_pending)
        _now_step = time.time()
        if _battle_like:
            st["hits"] = min(st["hits"] + 1, 3)
            st["battle_field_since"] = 0.0
            st["battle_field_gauge"] = False
            st["battle_field_frames"] = 0
        else:
            # v4.0.4: 검정이 유지 하한 이상이면 진입 증거가 흔들리는
            # 구간이라 hits를 깎지 않는다(25% 경계 왕복으로 진입 확정 실패 방지).
            if ratio < float(BATTLE_BLACK_EXIT_RATIO):
                st["hits"] = max(st["hits"] - 1, 0)
            if st.get("in_battle"):
                st["battle_field_frames"] = int(st.get("battle_field_frames", 0)) + 1
                if _now_step - float(st.get("battle_evidence_log_at", 0.0)) >= float(BATTLE_EVIDENCE_LOG_SEC):
                    st["battle_evidence_log_at"] = _now_step
                    _ev = battle_evidence(frame, True)
                    log_event(tag, f"전투 종료 확인 중: 검정 {_ev['black']:.0%}, 게이지 {_ev['gauge']}, "
                                   f"연속 비전투 {st['battle_field_frames']}프레임 "
                                   f"(확정 {int(BATTLE_EXIT_CONFIRM_FRAMES)}프레임+시간) -> 키 입력 보류/대기")
            if st.get("in_battle") and not st.get("battle_field_since"):
                st["battle_field_since"] = _now_step
                try:
                    _gauge_count, _gr = gauge_green_count(frame)
                except Exception:
                    _gauge_count = 0
                st["battle_field_gauge"] = _gauge_count >= int(GAUGE_GREEN_MIN)
        if not st["in_battle"] and st["hits"] >= max(1, int(BATTLE_ENTRY_CONFIRM_FRAMES)):
            st["in_battle"] = True
            st["pending_battle_until"] = 0.0
            st.pop("pending_battle_spot", None)
            log_event(tag, f"[{pname}] 전투 화면 감지 (검정 {ratio:.0%}"
                           f"{', 대기 중 보조 판정' if ratio < float(BATTLE_BLACK_RATIO) else ''}) -> "
                           f"{'전투 모드 시작' if BATTLE_MODE else '반자사 1 -> h'}")
            self.start_battle(idx, win, st, tag)  # v3.0: 전투 모드 / 끄면 기존 1 -> h
        elif (st["in_battle"] and st["hits"] == 0
              and int(st.get("battle_field_frames", 0)) >= max(1, int(BATTLE_EXIT_CONFIRM_FRAMES))
              and _now_step - float(st.get("battle_field_since") or _now_step)
              >= float(BATTLE_EXIT_GAUGE_CONFIRM_SEC
                       if st.get("battle_field_gauge")
                       else BATTLE_EXIT_CONFIRM_SEC)):
            # v4.0.1: hits 3->0(몇 주기)만으로 종료 확정하지 않습니다.
            # 카메라 이동 중 검정이 낮아진 프레임이 이어져도 확정 시간
            # 안에는 battle_tick의 뷰포트/목표 증거로 전투를 유지합니다.
            st["in_battle"] = False
            _ev = battle_evidence(frame, True)
            log_event(tag, f"전투 종료 확정 근거: 검정 {_ev['black']:.0%}, 게이지 {_ev['gauge']}, "
                           f"연속 비전투 {int(st.get('battle_field_frames', 0))}프레임")
            st["battle_field_since"] = 0.0
            st["battle_field_gauge"] = False
            st["battle_field_frames"] = 0
            st["gauge_empty_streak"] = 0
            st["gauge_empty_since"] = 0.0
            st["resume_at"] = time.time() + BATTLE_RESUME_DELAY
            # v3.0: 전투 모드로 순서까지 진행한 전투만 완료 횟수에 셉니다.
            if BATTLE_MODE and st.get("battle_phase") in ("open", "repeat", "retreat"):
                self.battle_done += 1
                took = time.time() - st.get("battle_started_at", time.time())
                log_event(tag, f"전투 완료 ({st.get('battle_units')}부대, {took:.0f}초) "
                               f"누적 {self.battle_done}회 -> {BATTLE_RESUME_DELAY:.0f}초 뒤 재개")
                ui_q.put(("battle_done", self.battle_done))
            elif BATTLE_MODE and st.get("battle_phase") == "timeout":
                log_event(tag, "전투 종료 (안전 상한 도달했던 전투라 완료 횟수에는 세지 않음)")
            else:
                log_event(tag, f"필드 복귀 -> {BATTLE_RESUME_DELAY:.0f}초 뒤 재개")
            st["battle_phase"] = None
            st["battle_units"] = None
            st["gauge_after_battle"] = True  # v3.8.5 전투 끝나면 게이지 한 번 체크
        if st["in_battle"] or _battle_like:
            if st["in_battle"]:
                # v3.5.1: 반자사는 클릭 후 무조작이 전제라, 전투가 비정상적으로
                # 길면 힐러 마나 부족/세팅 문제로 보고 알린다 (영상 가이드 근거).
                if (not BATTLE_MODE and BANJASA_BATTLE_MAX_SEC
                        and not st.get("battle_warned")
                        and time.time() - st.get("battle_started_at", time.time())
                        > float(BANJASA_BATTLE_MAX_SEC)):
                    st["battle_warned"] = True
                    log_event(tag, f"[{pname}] 반자사 전투가 {BANJASA_BATTLE_MAX_SEC}초를 넘겼습니다. "
                                   "힐러 마나/장수 체력 세팅을 확인하세요.", level="warning")
                    self.beep()
                self.battle_tick(idx, win, st, tag, frame, ratio)  # v3.0
            else:
                self.wstat(idx, "전투 중", ORANGE, f"검정 {ratio:.0%}")
            return "battle"
        if time.time() < st["resume_at"]:
            self.wstat(idx, "재개 대기", ORANGE, f"검정 {ratio:.0%}")
            return "battle"
        # v3.8.2: 우클릭한 몹에게 이동 중에는 다른 몹을 클릭하지 않는다.
        # diag9에서 1초 간격으로 계속 다른 몹을 클릭해 이동이 취소되며
        # 전투에 못 들어갔다. 전투가 시작되면 위 전투 분기가 먼저 처리한다.
        if time.time() < st.get("pending_battle_until", 0.0):
            # v3.8.5: 캐릭터가 이동 중이면 전투 들어갈 때까지 기다립니다.
            _now_m = time.time()
            if _now_m - st.get("pending_motion_at", 0.0) >= 0.15:
                _motion, _small = frame_motion(st.get("pending_prev_small"), frame)
                st["pending_prev_small"] = _small
                st["pending_motion_at"] = _now_m
                if _motion > float(FIELD_MOTION_THRESHOLD):
                    # v3.9.9: 전체 화면 변화는 몬스터 움직임으로도 생겨
                    # 8초까지 늘어났습니다 (diag16 클릭 간격 8/5/8초).
                    # 이동 중 대기는 유지하되 총 상한을 3.5초로 둡니다.
                    st["pending_battle_until"] = min(
                        st.get("pending_since", _now_m)
                        + float(FIELD_PENDING_MAX_SEC),
                        _now_m + 0.8)
            self.wstat(idx, "전투 진입 대기", ORANGE, f"{pname} · 이동 중")
            return "ok"
        elif st.get("pending_battle_until"):
            st["pending_battle_until"] = 0.0
            _spot = st.pop("pending_battle_spot", None)
            if _spot:
                window_state(win)["failed_spots"].append(
                    (_spot[0], _spot[1], time.time()))
            log_event(tag, "우클릭 후 전투 진입 없음 -> 다음 몹 탐색")

        # 게이지 감시
        gauge_txt = "게이지 꺼짐"
        if self.gauge_on:
            count, _roi = gauge_green_count(frame)
            _fill_min = gauge_low_threshold(frame)
            present = count > _fill_min
            st["gauge_empty"] = not present
            gauge_txt = f"포만감 {'충분' if present else '낮음'}({count}/{_fill_min})"
            if present:
                if st.get("gauge_after_battle"):
                    st["gauge_after_battle"] = False
                    log_event(tag, f"전투 후 포만감 확인: 충분 ({count}개)")
                st["gauge_empty_streak"] = 0
                st["gauge_empty_since"] = 0.0
                if not st["armed"]:
                    log_event(tag, f"포만감 감시 시작 (초록 픽셀 {count}개)")
                st["armed"] = True
                st["fails"] = 0
                st["warned"] = False
                st["retry_at"] = 0.0
                st["no_fill_cycles"] = 0  # v2.6: 게이지가 찼으니 "안 참" 횟수도 초기화
                st["no_fill_warned"] = False
                st["gauge_cooldown_until"] = 0.0
                st["gauge_block_until"] = 0.0
            else:
                # v3.8.2: 721개 -> 0개처럼 갑자기 사라지면 가림/캡처 오판일 수
                # 있어 연속 확인 전에는 alt+1을 보내지 않는다.
                if not st.get("gauge_empty_streak"):
                    st["gauge_empty_since"] = time.time()
                st["gauge_empty_streak"] = st.get("gauge_empty_streak", 0) + 1
                if time.time() - st["dbg"] > 3:
                    log_event(tag, f"포만감 확인: 초록 {count}개 (보충 기준 {_fill_min}) "
                                  f"즉시채움={GAUGE_FIRE_WITHOUT_ARM} 실패횟수={st['fails']} "
                                  f"안참횟수={st.get('no_fill_cycles', 0)}")
                    st["dbg"] = time.time()
                if (time.time() < st.get("gauge_cooldown_until", 0.0)):
                    pass  # v3.7.7: 게이지 실패 쿨다운 중에는 누르지 않고 사냥을 계속한다
                elif ((st.get("gauge_after_battle")
                       and (st.get("gauge_empty_streak", 0) < int(GAUGE_AFTER_BATTLE_CONFIRM)
                            or time.time() - st.get("gauge_empty_since", 0.0)
                            < float(GAUGE_AFTER_BATTLE_CONFIRM_SEC)))
                      or (not st.get("gauge_after_battle")
                          and (st.get("gauge_empty_streak", 0) < int(GAUGE_EMPTY_CONFIRM)
                               or time.time() - st.get("gauge_empty_since", 0.0)
                               < float(GAUGE_EMPTY_CONFIRM_SEC)))):
                    # v4.0.1: 전투 직후 한 프레임 초록 0만으로 alt+1을 보내지
                    # 않습니다. diag17 게이지 0 반복은 전투 UI를 필드로 오판한
                    # 상태에서 즉시 채우기를 시도한 것이었습니다.
                    pass  # 빈 판정 연속 확인 중
                elif (st["armed"] or GAUGE_FIRE_WITHOUT_ARM) and time.time() - st["last_press"] > GAUGE_MIN_INTERVAL:
                    if st["fails"] >= GAUGE_MAX_RETRY:
                        # v2.1: 예전에는 여기서 영원히 멈췄습니다. 쿨다운이 지나면 실패 횟수를
                        # 0으로 되돌리고 다시 누릅니다. 게이지가 계속 비어 있으면 절대 포기하지 않습니다.
                        if st.get("retry_at", 0.0) and time.time() >= st["retry_at"]:
                            log_event(tag, f"게이지 재시도: {GAUGE_RETRY_COOLDOWN:.0f}초 쿨다운 지남 -> "
                                          f"다시 {'+'.join(GAUGE_KEYS)}을 누릅니다")
                            st["fails"] = 0
                            st["warned"] = False
                            st["retry_at"] = 0.0
                        elif not st["warned"]:
                            st["retry_at"] = time.time() + GAUGE_RETRY_COOLDOWN
                            log_event(tag, f"게이지가 안 채워집니다. alt+1 입력이 게임에 안 먹히는지 확인하세요. "
                                          f"{GAUGE_RETRY_COOLDOWN:.0f}초 뒤 다시 시도합니다.", level="warning")
                            st["warned"] = True
                    else:
                        recheck, _l, _t = grab(win)  # 누르기 직전에 전투 화면인지 한 번 더 확인
                        if is_battle_frame(recheck, st.get("in_battle")):
                            return "battle"
                        # (v2.4) 예전에는 누르기 전에 "게이지 채우는 중" 로그를 남기고
                        # press_gauge_keys의 반환값을 무시했습니다. 창 활성화가 실패해도
                        # 로그만 보고 채우는 줄 알았습니다. 이제 먼저 누르고, 실제
                        # 결과를 보고 로그를 남깁니다. 활성화 실패면 키를 보내지 않습니다.
                        if st.get("gauge_after_battle"):
                            st["gauge_after_battle"] = False
                            log_event(tag, "전투 후 포만감 10% 이하 -> 미리 채웁니다")
                        self.wstat(idx, "게이지 채우는 중", ACCENT, gauge_txt)
                        _res = press_gauge_keys(win, gui_hwnd=getattr(self, "gui_hwnd", None))
                        # (v2.6) "실패"는 입력이 게임에 닿지 않은 경우에만 셉니다.
                        # 키를 보냈는데 게이지가 안 찬 것은 60초 쿨다운 대상이 아닙니다.
                        # 예전에는 누를 때마다 fails를 올려서, 키가 잘 갔는데도 3번 뒤 60초를
                        # 쉬었습니다. 그 60초 동안 게이지가 빈 채로 멈춰 보인 것이 #2의
                        # "또 안 채워짐" 현상과 같습니다.
                        _input_failed = (not _res.get("activated")
                                         or _res.get("foreground_lost")
                                         or _res.get("failed", 0) >= GAUGE_PRESS_COUNT)
                        if _res.get("battle_aborted"):
                            self.wstat(idx, "전투 중", ORANGE, "게이지 채우다 전투 시작, 중단")
                            log_event(tag, f"전투 시작 감지, 게이지 채움 중단 "
                                              f"({_res.get('battle_sent', 0)}회 보낸 뒤)")
                            st["in_battle"] = True
                            st["hits"] = 2
                            st["last_press"] = time.time()
                            self.start_battle(idx, win, st, tag)  # v3.0
                            return "battle"
                        if _res.get("filled_after"):
                            log_event(tag, f"게이지가 찼습니다 (초록 {_res.get('green_after', 0)}개)")
                            st["fails"] = 0
                            st["warned"] = False
                            st["no_fill_cycles"] = 0
                            st["no_fill_warned"] = False
                        elif not _res.get("activated"):
                            self.wstat(idx, "게이지 채움 실패", RED,
                                       f"창 활성화 실패 (포그라운드: '{_res.get('foreground_after') or '알 수 없음'}')")
                            log_event(tag, "게이지 채움 실패: 창 활성화가 안 돼 키를 보내지 않았습니다. "
                                          f"현재 포그라운드: '{_res.get('foreground_after') or '알 수 없음'}'. "
                                          "도우미 창을 클릭한 직후면 잠시 뒤 다시 시도합니다.", level="warning")
                            st["fails"] += 1
                        elif _res.get("foreground_lost"):
                            self.wstat(idx, "게이지 채움 중단", RED,
                                       f"다른 창이 앞으로 옴 ('{_res.get('lost_to') or '알 수 없음'}')")
                            log_event(tag, "게이지 채움 중단: 누르는 도중 다른 창이 앞으로 와서 "
                                          f"나머지 키를 보내지 않았습니다 (가로챈 창: '{_res.get('lost_to') or '알 수 없음'}'). "
                                          "다음 주기에 다시 시도합니다.", level="warning")
                            st["fails"] += 1
                        elif _input_failed:
                            log_event(tag, f"게이지 채움 시도: {'+'.join(GAUGE_KEYS)} x{GAUGE_PRESS_COUNT} "
                                          f"(스캔 코드 {_res.get('scancode', 0)}회, VK {_res.get('vk', 0)}회, "
                                          f"실패 {_res.get('failed', 0)}회) — 키 입력이 게임에 안 먹혔습니다.", level="warning")
                            st["fails"] += 1
                        else:
                            # 키는 보냈는데 게이지가 아직 안 찼습니다. 실패가 아니므로
                            # 60초 쿨다운에 들어가지 않고, 다음 주기에도 다시 누릅니다.
                            # 3번 연속 이러면 음식이 없는 게 가장 의심됩니다.
                            st["fails"] = 0
                            st["warned"] = False
                            st["no_fill_cycles"] = st.get("no_fill_cycles", 0) + 1
                            log_event(tag, f"포만감 낮음 -> {'+'.join(GAUGE_KEYS)} x{GAUGE_PRESS_COUNT} "
                                          f"(스캔 코드 {_res.get('scancode', 0)}회) 보냈으나 아직 기준 미달 "
                                          f"({_res.get('green_after', 0)}개, {st['no_fill_cycles']}회째)")
                            if st["no_fill_cycles"] >= GAUGE_MAX_RETRY and not st.get("no_fill_warned"):
                                log_event(tag, "키를 보냈는데도 게이지가 안 찹니다. 음식(밥)이 "
                                              f"{tag} 창 캐릭터 인벤토리에 있는지 확인하세요. "
                                              f"{GAUGE_RETRY_COOLDOWN:.0f}초 동안 게이지는 쉬고 사냥은 계속합니다.",
                                          level="warning")
                                notify_telegram(f"[NoriTool] {tag} 게이지가 안 찹니다. "
                                                "음식이 있는지 확인하세요. 사냥은 계속합니다.",
                                                key="gauge_no_fill")
                                st["no_fill_warned"] = True
                                st["gauge_cooldown_until"] = time.time() + float(GAUGE_RETRY_COOLDOWN)
                                st["no_fill_cycles"] = 0
                        if not _res.get("filled_after") and not _res.get("battle_aborted"):
                            # v4.0.4 diag18: 게이지 41->0, "배고파서 더는 못 걷겠다"
                            # 상태에서 우클릭/전투 진입 대기만 반복했다. 채우기에
                            # 실패하면 클릭을 잠시 멈추고 게이지부터 다시 본다.
                            # 검출 오판이면 상한 뒤 사냥을 재개한다.
                            st["gauge_block_until"] = time.time() + float(GAUGE_RETRY_COOLDOWN)
                        st["armed"] = False
                        st["last_press"] = time.time()
                        # v3.7.7: 게이지 처리가 사냥을 막지 않게, 여기서 끝내지 않고
                        # 아래 몬스터 탐지로 이어간다.

        # v3.8.1: 필드 우클릭 최소 간격. diag8에서 초당 여러 번 클릭이
        # 몰려 전투 진입 전에 과도하게 클릭했습니다.
        if (st.get("last_field_click_at")
                and time.time() - st["last_field_click_at"] < float(CLICK_MIN_INTERVAL)):
            self.wstat(idx, "작동 중 · 클릭 간격 대기", GREEN,
                       f"{pname} · 검정 {ratio:.0%}")
            return "ok"

        if (self.gauge_on and st.get("gauge_empty")
                and time.time() < st.get("gauge_block_until", 0.0)):
            self.wstat(idx, "포만감 낮음 · 채움 대기", RED,
                       f"{pname} · {gauge_txt} · 음식/alt+1 확인")
            return "ok"

        # 몬스터 탐지 + 이름표 확인 + 우클릭 (v2: 이 창의 상태만 씁니다)
        wst = window_state(win)
        found = detect(frame, self.templates_by_profile.get(pname, []), win=win, state=wst)
        n = int(wst["last_best_score"]) if MODE.startswith("color") else 0
        if found:
            if wst["last_candidates"]:
                cand_list = [(c[1], c[2]) for c in wst["last_candidates"]]  # 캐릭터 가까운 순
            else:
                cand_list = [(found[0], found[1])]
            now = time.time()
            _fail_r = scaled_px(FAIL_RADIUS, win.width)
            wst["failed_spots"][:] = [f for f in wst["failed_spots"] if now - f[2] < FAIL_COOLDOWN]
            tried = 0
            fronted = False
            for cx, cy in cand_list:
                ax, ay = left + cx, top + cy
                if any(abs(ax - fx) < _fail_r and abs(ay - fy) < _fail_r
                       for fx, fy, _t in wst["failed_spots"]):
                    continue
                if monster_engaged(frame, cx, cy):
                    wst["failed_spots"].append((ax, ay, now))
                    log_event(tag, f"[{pname}] 이미 전투 중인 몬스터 건너뜀 ({ax}, {ay})")
                    continue
                if tried >= MAX_TRIES_PER_SCAN:
                    break
                if not fronted:
                    bring_to_front(win)
                    fronted = True
                tried += 1
                self.stats["tries"] += 1
                if click_target(left, top, cx, cy, win, frame, state=wst):
                    self.stats["clicks"] += 1
                    st["last_click_at"] = time.time()
                    st["last_field_click_at"] = time.time()
                    st["pending_battle_until"] = time.time() + float(FIELD_CLICK_WAIT_SEC)
                    st["pending_battle_spot"] = (ax, ay)
                    st["pending_since"] = time.time()
                    st["pending_prev_small"] = None
                    st["stuck_warned"] = False
                    log_event(tag, f"[{pname}] 우클릭 ({ax}, {ay})")
                    break
            ui_q.put(("stat", "tries", self.stats["tries"]))
            ui_q.put(("stat", "clicks", self.stats["clicks"]))

        if not found and not MODE.startswith("color"):
            _now = time.time()
            if _now - st.get("last_detect_log", 0) >= 30:
                st["last_detect_log"] = _now
                log_event(tag, f"[{pname}] 몬스터 못 찾음 - 최고 유사도 "
                               f"{wst['last_best_score']:.2f} (기준 {THRESHOLD}, "
                               f"배율 {wst.get('last_best_scale')})", level="warning")
        detail = f"{pname} · {gauge_txt} · 후보 {n} · 검정 {ratio:.0%}"
        if st.get("item_best", 0.0) >= 0.55:  # v2.3: 영혼석이 아슬아슬하게 보일 때만 최고 유사도를 표시
            detail += f" · 영혼석 {st['item_best']:.2f}"
        self.wstat(idx, "작동 중", GREEN, detail)
        return "ok"


class App:
    def __init__(self):
        sys.stdout = QueueWriter()
        sys.stderr = QueueWriter()

        self.root = tk.Tk()
        self.root.title(f"NoriTool ({GUI_VERSION})")
        load_app_icon(self.root)
        self.root.configure(bg=BG)
        self.ui = max(1.0, self.root.winfo_fpixels("1i") / 96)
        self.width = min(int(1320 * self.ui), self.root.winfo_screenwidth() - 20)
        self.closed = False

        self.engine = Engine()
        self.chips = {}
        self.cells = []
        self.prev_keys = {}
        self.last_scan = 0.0
        self.tries = 0
        self.clicks = 0
        self.run_start = None      # 시작을 누른 시각 (정지 중이면 None)
        self.accum = 0.0           # 정지 전까지 누적된 가동 시간(초)
        self.show_set = False
        self.show_log = False
        self.timer_var = tk.StringVar(value="0")
        self.close_var = tk.BooleanVar(value=False)

        self.build()
        self.root.geometry("+10+10")
        self.fit()

        self.hotkeys = [
            ("toggle", (0x77, 0x24), self.toggle),
            ("save", (0x76, 0x2D), save_template),
            ("debug", (0x79, 0x2E), save_debug),
            ("gauge", (0x75, 0x21), check_gauge),
            ("hover", (0x74, 0x22), check_hover),
            ("alert_save", (0x73,), save_alert_template),
            ("item_save", (0x72,), save_item_template),
            ("quit", (0x78, 0x23), self.close),
        ]
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        try:
            self.engine.gui_hwnd = self.root.winfo_id()  # v2.4: 도우미 창 HWND (포그라운드 진단용)
        except Exception:
            pass
        prepare_workspace()
        self.engine.thread.start()
        if AUTO_START:
            # v3.7 원클릭: 켜고 0.8초 뒤 자동 시작 (창 감지·프로필·포만감은 엔진이 처리)
            self.root.after(800, lambda: self.toggle() if not self.engine.running else None)
            print("자동 시작: 0.8초 뒤 사냥을 시작합니다 (끄려면 config.json AUTO_START=false)")
        print(f"버전: 도우미 {GUI_VERSION} / 봇 파일 {globals().get('VERSION', '구버전')}")
        print("F8 시작·정지 / F7 템플릿 저장 / F10 후보 확인 / F6 게이지·미니맵 판정 확인 / F5 이름표 확인 / F4 팝업 저장 / F3 영혼석 저장")
        print("창별 프로필: " + ", ".join(
            f"#{i + 1} {profile_name_for(i)}" for i in range(4))
            + " (창 카드에서 변경, 거북궁사=전투 모드 / 석사자=반자사 1 -> h)")
        print("거상 창은 왼쪽부터 #1, #2, #3 순서로 번갈아 처리합니다 (3클라 동시 운용 가능)")
        self.root.after(40, self.tick)

    # ---------- 화면 구성 ----------
    def fit(self):
        """가로 폭은 유지하고 세로는 내용에 맞춤"""
        self.root.update_idletasks()
        self.root.geometry(f"{self.width}x{self.root.winfo_reqheight()}")

    def button(self, parent, text, cmd, bg, hover, size=10, bold=False, pady=8):
        # v2.5: 평면 버튼 + 여유 있는 패딩. 테두리 대신 배경색 대비로 구분한다.
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg="#ffffff", activebackground=hover,
                      activeforeground="#ffffff", relief="flat", bd=0, cursor="hand2",
                      font=(FONT, size, "bold" if bold else "normal"), pady=pady, padx=14)
        b.bind("<Enter>", lambda e: b.config(bg=hover))
        b.bind("<Leave>", lambda e: b.config(bg=bg))
        return b

    def chip(self, parent, key, title, width, show=True):
        # v3.8.9 UI 정리: 자주 보는 숫자만 상단에, 나머지는 숨겨 두고 값만 갱신
        box = tk.Frame(parent, bg=CARD2, highlightbackground=BORDER, highlightthickness=1)
        if show:
            box.pack(side="left", padx=(0, 10), pady=12)
        tk.Label(box, text=title, bg=CARD2, fg=MUTED, font=(FONT, 8)).pack(padx=12, pady=(7, 0))
        lbl = tk.Label(box, text="-", bg=CARD2, fg=TEXT, font=(FONT, 14, "bold"), width=width)
        lbl.pack(padx=12, pady=(1, 7))
        self.chips[key] = lbl

    def set_chip(self, key, text, fg=None):
        lbl = self.chips[key]
        if lbl.cget("text") != text:
            lbl.config(text=text)
        if fg and lbl.cget("fg") != fg:
            lbl.config(fg=fg)

    def slider(self, parent, label, attr, lo, hi, step, mult=1.0, suffix=""):
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text=label, bg=CARD, fg=TEXT, font=(FONT, 9)).pack(side="left")
        val_lbl = tk.Label(row, bg=CARD, fg=ACCENT, font=(FONT, 9, "bold"))
        val_lbl.pack(side="right")
        as_int = (mult == 1.0 and float(step).is_integer())

        def on_change(v):
            x = float(v)
            value = int(round(x)) if as_int else round(x * mult, 4)
            globals()[attr] = value
            save_config()  # v2: 슬라이더 변경값을 config.json에 저장 (재시작 후에도 유지)
            val_lbl.config(text=f"{x:g}{suffix}")

        sc = tk.Scale(parent, from_=lo, to=hi, resolution=step, orient="horizontal", showvalue=0,
                      bg=CARD, fg=TEXT, troughcolor=BORDER, highlightthickness=0, bd=0,
                      sliderrelief="flat", activebackground=ACCENT, command=on_change)
        sc.set(globals()[attr] / mult)
        sc.pack(fill="x")

    def check(self, parent, text, var, cmd):
        tk.Checkbutton(parent, text=text, variable=var, command=cmd, bg=CARD, fg=TEXT,
                       selectcolor=CARD2, activebackground=CARD, activeforeground=TEXT,
                       font=(FONT, 9), anchor="w", bd=0, highlightthickness=0).pack(fill="x", pady=(4, 0))

    def section(self, parent, text):
        # v2.5: 설정 서랍 소제목
        tk.Label(parent, text=text, bg=CARD, fg=ACCENT, font=(FONT, 10, "bold")).pack(
            anchor="w", pady=(10, 2))

    def make_diagnostic(self):
        """진단 zip을 바탕화면에 만들고 위치를 알려준 뒤 폴더를 엽니다."""
        try:
            path = make_diagnostic_zip()
        except Exception as e:
            print(f"진단 파일 만들기 실패: {e}")
            try:
                ctypes.windll.user32.MessageBoxW(
                    0, f"진단 파일을 만들지 못했습니다.\n{e}", "NoriTool", 0x10)
            except Exception:
                pass
            return
        print(f"진단 파일 생성: {path}")
        try:
            ctypes.windll.user32.MessageBoxW(
                0, f"진단 파일을 만들었습니다.\n\n{path}\n\n이 파일을 그대로 보내주세요.",
                "NoriTool", 0x40)
        except Exception:
            pass
        try:
            os.startfile(os.path.dirname(path))
        except Exception:
            pass


    def toggle_key_record(self):
        """수동 사냥 키 기록 시작/중지 (v3.8.8)."""
        if key_record_running():
            stop_key_record()
            self.key_record_btn.config(text="키 기록 시작")
            print("키 기록을 중지했습니다. 진단 파일 만들기를 눌러 보내주세요.")
        else:
            if start_key_record():
                self.key_record_btn.config(text="키 기록 중지 ●")
                print("키 기록 중입니다. 직접 사냥하세요. 끝나면 키 기록 중지를 누르세요.")

    def build(self):
        root = self.root

        # ===== 가로바 =====
        bar = tk.Frame(root, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        bar.pack(fill="x", padx=10, pady=(10, 0))

        # Codex v4.0.5 UI: 제목/도구, 실행 요약, 창 카드의 세 줄로 나눠
        # 시작 버튼과 상태 카드가 한 줄에 몰리는 기존 배치를 정리합니다.
        header = tk.Frame(bar, bg=CARD)
        header.pack(fill="x", padx=14, pady=(12, 8))
        right = tk.Frame(header, bg=CARD)
        right.pack(side="right")
        self.button(right, "텔레그램", self.open_telegram, CARD2, "#2e3446", size=9, pady=6).pack(side="left", padx=(0, 6))
        self.key_record_btn = self.button(right, "키 기록 시작", self.toggle_key_record, CARD2, "#2e3446", size=9, pady=6)
        self.key_record_btn.pack(side="left", padx=(0, 6))
        self.button(right, "진단 파일", self.make_diagnostic, CARD2, "#2e3446", size=9, pady=6).pack(side="left", padx=(0, 6))
        self.button(right, "설정 ▾", self.toggle_set, CARD2, "#2e3446", size=9, pady=6).pack(side="left")

        # 왼쪽: 제목 + 부제 + 상태 (v2.5)
        left = tk.Frame(header, bg=CARD)
        left.pack(side="left", padx=(0, 10))
        tk.Label(left, text="NoriTool", bg=CARD, fg=TEXT, font=(FONT, 14, "bold")).pack(anchor="w")
        tk.Label(left, text=f"PERSONAL TOOL  /  {GUI_VERSION}  /  창별 프로필", bg=CARD, fg=MUTED, font=(FONT, 8)).pack(anchor="w")
        self.pill = tk.Label(left, text="정지", bg=GRAY, fg="#ffffff", font=(FONT, 9, "bold"), padx=10, pady=2)
        self.pill.pack(anchor="w", pady=(5, 0))

        tk.Frame(bar, bg=BORDER, height=1).pack(fill="x", padx=14)
        controls = tk.Frame(bar, bg=CARD)
        controls.pack(fill="x", padx=14, pady=10)

        # 시작 버튼 — 시작은 초록, 정지는 빨강 (toggle에서 바꿈)
        self.main_btn = self.button(controls, "▶  시작 (F8)", self.toggle, START, START_H, size=12, bold=True, pady=12)
        self.main_btn.pack(side="left", padx=(0, 12))

        # 숫자 칩
        self.chip(controls, "time", "가동 시간", 8)
        self.chip(controls, "battle", "전투 완료", 7)
        # 아래 숫자는 상단에서 숨기고 설정 서랍 통계로만 본다 (값 갱신은 유지)
        self.chip(controls, "left", "종료까지", 8, show=False)
        self.chip(controls, "clicks", "시도 / 클릭", 9, show=False)
        self.chip(controls, "item", "선조의 영혼석 (추정치)", 12, show=False)

        # 거상 창 칸
        win_row = tk.Frame(bar, bg=CARD)
        win_row.pack(fill="x", padx=14, pady=(0, 12))
        self.win_box = tk.Frame(win_row, bg=CARD)
        self.win_box.pack(side="left")
        for i in range(MAX_WINDOWS):
            # v2.5: 창 카드 — 테두리 카드 + 상태 알약 + 상세 + 게이지 색줄
            cell = tk.Frame(self.win_box, bg=CARD2, highlightbackground=BORDER, highlightthickness=1)
            top = tk.Frame(cell, bg=CARD2)
            top.pack(anchor="w", padx=8, pady=(6, 0))
            var = tk.BooleanVar(value=True)
            tk.Checkbutton(top, text=f"창 #{i + 1}", variable=var,
                           command=lambda i=i, v=var: self.engine.enabled.__setitem__(i, v.get()),
                           bg=CARD2, fg=TEXT, selectcolor=CARD, activebackground=CARD2, activeforeground=TEXT,
                           font=(FONT, 10, "bold"), bd=0, highlightthickness=0).pack(side="left")
            pill = tk.Label(top, text="대기", bg=GRAY, fg="#ffffff", font=(FONT, 9, "bold"), padx=8, pady=1)
            pill.pack(side="left", padx=(6, 0))
            # v3.5: 창별 프로필 선택 (거북궁사 본캐 / 석사자 반자사)
            prof_var = tk.StringVar(value=profile_name_for(i))
            def _on_profile(_v=None, i=i, v=prof_var):
                while len(WINDOW_PROFILES) <= i:
                    WINDOW_PROFILES.append("석사자")
                WINDOW_PROFILES[i] = v.get()
                save_config()
                print(f"창 #{i + 1} 프로필: {v.get()}")
            prof_menu = tk.OptionMenu(cell, prof_var, *PROFILE_DEFS.keys(), command=_on_profile)
            prof_menu.config(bg=CARD, fg=TEXT, activebackground=CARD, activeforeground=TEXT,
                             font=(FONT, 9, "bold"), bd=0, highlightthickness=0, cursor="hand2")
            prof_menu["menu"].config(bg=CARD2, fg=TEXT, font=(FONT, 9))
            prof_menu.pack(anchor="w", padx=8, pady=(2, 0))
            detail = tk.Label(cell, text="", bg=CARD2, fg=MUTED, font=(FONT, 8), anchor="w")
            detail.pack(anchor="w", padx=8)
            gauge_bar = tk.Frame(cell, bg=GRAY, height=4)
            gauge_bar.pack(fill="x", padx=8, pady=(4, 8))
            cell.grid(row=0, column=i, padx=(0, 10))
            cell.grid_remove()
            self.cells.append((cell, var, pill, detail, gauge_bar, prof_var))
        self.win_empty = tk.Label(self.win_box, text="거상 창 없음", bg=CARD, fg=ORANGE, font=(FONT, 9))
        self.win_empty.grid(row=0, column=MAX_WINDOWS)

        self.set_chip("time", "00:00:00")
        self.set_chip("left", "끔", MUTED)
        self.set_chip("clicks", "0 / 0")
        self.set_chip("item", "0개 (0회)")
        self.set_chip("battle", "0회")  # v3.0

        # ===== 설정 서랍 =====
        self.drawer_set = tk.Frame(root, bg=CARD)
        cols = []
        for i in range(3):
            c = tk.Frame(self.drawer_set, bg=CARD)
            c.grid(row=0, column=i, sticky="nsew", padx=14, pady=(8, 4))
            self.drawer_set.columnconfigure(i, weight=1, uniform="c")
            cols.append(c)
        self.section(cols[0], "텔레그램 핸드폰 알림")
        tk.Label(cols[0], text="운영자 팝업·멈춤·오류 때 핸드폰으로 알립니다.\n"
                               "봇 만드는 순서는 설치안내.txt 참고",
                 bg=CARD, fg=MUTED, font=(FONT, 8), justify="left").pack(anchor="w")
        self.var_tg_token = tk.StringVar(value=str(TELEGRAM_BOT_TOKEN or ""))
        self.var_tg_chat = tk.StringVar(value=str(TELEGRAM_CHAT_ID or ""))
        tk.Label(cols[0], text="봇 토큰", bg=CARD, fg=MUTED,
                 font=(FONT, 8)).pack(anchor="w", pady=(4, 0))
        tk.Entry(cols[0], textvariable=self.var_tg_token, show="*",
                 bg=CARD2, fg=TEXT, insertbackground=TEXT,
                 relief="flat").pack(fill="x")
        tk.Label(cols[0], text="채팅 ID", bg=CARD, fg=MUTED,
                 font=(FONT, 8)).pack(anchor="w", pady=(4, 0))
        tk.Entry(cols[0], textvariable=self.var_tg_chat,
                 bg=CARD2, fg=TEXT, insertbackground=TEXT,
                 relief="flat").pack(fill="x")
        _tg_row = tk.Frame(cols[0], bg=CARD)
        _tg_row.pack(anchor="w", pady=(6, 0))
        self.button(_tg_row, "알림 설정 저장", self.save_telegram, CARD2,
                    "#2e3446", size=9, pady=4).pack(side="left", padx=(0, 6))
        self.button(_tg_row, "테스트 알림", self.test_telegram, CARD2,
                    "#2e3446", size=9, pady=4).pack(side="left")
        self.section(cols[0], "탐지")
        self.slider(cols[0], "이름표 최소 주황 픽셀", "ORANGE_MIN", 5, 100, 1)
        self.slider(cols[0], "흰색 밝기 기준 (낮출수록 넓게 찾음)", "COLOR_V_MIN", 120, 230, 1)
        self.slider(cols[0], "전투 화면 검정 비율", "BATTLE_BLACK_RATIO", 10, 60, 1, mult=0.01, suffix="%")
        self.section(cols[1], "속도 · 영혼석")
        self.slider(cols[1], "탐색 주기 (초, 작을수록 빠름)", "SCAN_INTERVAL", 0.05, 1.0, 0.05)
        self.slider(cols[1], "불길 판정 픽셀 (낮출수록 더 많이 건너뜀)", "FIRE_MIN", 5, 150, 1)
        self.slider(cols[1], "영혼석 아이콘 일치 기준", "ITEM_THRESHOLD", 50, 95, 1, mult=0.01, suffix="%")
        self.slider(cols[1], "획득창 1회당 영혼석 개수", "ITEM_PER_DROP", 1, 100, 1)
        self.section(cols[2], "동작")

        self.var_hover = tk.BooleanVar(value=HOVER_VERIFY)
        self.var_gauge = tk.BooleanVar(value=True)
        self.var_unarmed = tk.BooleanVar(value=GAUGE_FIRE_WITHOUT_ARM)
        self.var_fire = tk.BooleanVar(value=FIRE_SKIP)
        self.var_top = tk.BooleanVar(value=False)
        self.check(cols[2], "마우스를 올려 이름표가 뜰 때만 클릭", self.var_hover,
                   lambda: (_set_global("HOVER_VERIFY", self.var_hover.get()), save_config()))
        self.check(cols[2], "게이지가 없어지면 alt+1 x10", self.var_gauge,
                   lambda: setattr(self.engine, "gauge_on", self.var_gauge.get()))
        self.check(cols[2], "시작할 때 게이지가 이미 없어도 바로 채우기", self.var_unarmed,
                   lambda: (_set_global("GAUGE_FIRE_WITHOUT_ARM", self.var_unarmed.get()), save_config()))
        self.check(cols[2], "불길에 싸인(전투 중) 몬스터는 건너뛰기", self.var_fire,
                   lambda: (_set_global("FIRE_SKIP", self.var_fire.get()), save_config()))
        self.check(cols[2], "타이머가 끝나면 도우미 창도 닫기", self.close_var, lambda: None)
        self.check(cols[2], "이 창을 항상 위에 표시", self.var_top,
                   lambda: self.root.attributes("-topmost", self.var_top.get()))
        self.section(cols[2], "창별 프로필 (v3.5)")
        tk.Label(cols[2], text="창 카드에서 거북궁사/석사자를 고르세요.\n"
                               "거북궁사=전투 모드, 석사자=반자사(1 -> h)",
                 bg=CARD, fg=MUTED, font=(FONT, 8), justify="left").pack(anchor="w")
        self.slider(cols[2], "E·R 반복 간격 (초)", "BATTLE_REPEAT_INTERVAL", 0.05, 1.5, 0.01)

        helpers = tk.Frame(self.drawer_set, bg=CARD)
        helpers.grid(row=1, column=0, columnspan=3, sticky="ew", padx=14, pady=(4, 12))
        _misc = tk.Frame(self.drawer_set, bg=CARD)
        _misc.grid(row=2, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 12))
        tk.Label(_misc, text="종료 타이머", bg=CARD, fg=TEXT, font=(FONT, 9, "bold")).pack(side="left")
        tk.Spinbox(_misc, from_=0, to=999, width=4, textvariable=self.timer_var, bg=CARD2, fg=TEXT,
                   buttonbackground=CARD2, relief="flat", insertbackground=TEXT, justify="center",
                   font=(FONT, 10)).pack(side="left", padx=6)
        tk.Label(_misc, text="분 (0=끔)", bg=CARD, fg=MUTED, font=(FONT, 8)).pack(side="left", padx=(0, 14))
        self.button(_misc, "로그 ▾", self.toggle_log, CARD2, "#2e3446", size=9, pady=5).pack(side="left", padx=(0, 6))
        self.button(_misc, "창 정렬", arrange_windows, CARD2, "#2e3446", size=9, pady=5).pack(side="left", padx=(0, 6))
        self.button(_misc, "초기화", self.reset, CARD2, "#2e3446", size=9, pady=5).pack(side="left")
        btns = [("템플릿 저장 F7", save_template), ("후보 확인 F10", save_debug),
                ("이름표 확인 F5", check_hover), ("게이지·미니맵 F6", check_gauge),
                ("alt+1 입력 테스트", self.test_keys),
                ("마패 팝업 저장 F4", lambda: save_alert_template("마패 인증")),
                ("보안문자 팝업 저장", lambda: save_alert_template("보안문자")),
                ("영혼석 아이콘 저장 F3", save_item_template)]
        for text, fn in btns:
            self.button(helpers, text, lambda f=fn: self.safe(f), CARD2, "#2e3446", size=9, pady=5).pack(
                side="left", padx=(0, 6))

        # ===== 로그 서랍 =====
        self.drawer_log = tk.Frame(root, bg=CARD)
        log_head = tk.Frame(self.drawer_log, bg=CARD)
        log_head.pack(fill="x", padx=12, pady=(10, 0))
        tk.Label(log_head, text="활동 로그", bg=CARD, fg=ACCENT, font=(FONT, 10, "bold")).pack(side="left")
        self.button(log_head, "지우기", self.clear_log, CARD2, "#2e3446", size=9, pady=3).pack(side="right")
        self.log = tk.Text(self.drawer_log, height=9, bg="#0d0f14", fg=TEXT, bd=0, highlightthickness=0,
                           wrap="word", font=("Consolas", 9), state="disabled", padx=8, pady=6)
        self.log.pack(fill="both", expand=True, padx=12, pady=(6, 12))
        self.log.tag_config("ok", foreground=GREEN)
        self.log.tag_config("info", foreground=ORANGE)
        self.log.tag_config("muted", foreground=MUTED)
        self.log.tag_config("err", foreground=RED)

    def open_telegram(self):
        # v3.7.6: 상단 버튼으로 설정 서랍을 바로 엽니다 (텔레그램이 맨 위).
        self.show_set = True
        self.relayout()

    def save_telegram(self):
        _set_global("TELEGRAM_BOT_TOKEN", self.var_tg_token.get().strip())
        _set_global("TELEGRAM_CHAT_ID", self.var_tg_chat.get().strip())
        save_config()
        log_event("", "텔레그램 알림 설정을 저장했습니다.")

    def test_telegram(self):
        self.save_telegram()
        def _run():
            ok = send_telegram("[NoriTool] 테스트 알림입니다. "
                               "팝업·멈춤·오류 때 이렇게 알려드립니다.",
                               key="test", force=True)
            log_event("", "텔레그램 테스트 알림 전송 " +
                      ("성공" if ok else "실패 (토큰·채팅 ID를 확인하세요)"),
                      level="info" if ok else "warning")
        threading.Thread(target=_run, daemon=True).start()

    def clear_log(self):
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.config(state="disabled")

    def relayout(self):
        self.drawer_set.pack_forget()
        self.drawer_log.pack_forget()
        if self.show_set:
            self.drawer_set.pack(fill="x", padx=8, pady=(6, 0))
        if self.show_log:
            self.drawer_log.pack(fill="both", expand=True, padx=8, pady=(6, 0))
        self.fit()

    def toggle_set(self):
        self.show_set = not self.show_set
        self.relayout()

    def toggle_log(self):
        self.show_log = not self.show_log
        self.relayout()

    # ---------- 동작 ----------
    def safe(self, fn):
        try:
            fn()
        except Exception:
            traceback.print_exc()

    def test_keys(self):
        """게이지 감지와 상관없이 지금 바로 alt+1 x10 을 눌러 봄 (마우스가 올라간 창, 없으면 #1).
        v2.2: 누른 결과를 방법별(스캔 코드 / VK / keyboard / pyautogui / 실패)로
        noritool.log와 GUI 로그에 남깁니다."""
        win = find_window()
        if not win:
            print("게임 창을 찾지 못했습니다.")
            return
        print(f"입력 테스트: {'+'.join(GAUGE_KEYS)} x{GAUGE_PRESS_COUNT} "
              f"(방법 {globals().get('GAUGE_KEY_METHOD', 'scancode')} 우선)")

        def _run():
            # v2.4: 도우미 창 HWND를 넘겨, 테스트 버튼을 누른 뒤 도우미 창이 앞에
            # 남아 있어 게임 창으로 전환이 안 된 경우를 로그로 구분합니다.
            try:
                _gh = self.root.winfo_id()
            except Exception:
                _gh = None
            result = press_gauge_keys(win, gui_hwnd=_gh)  # 이미 결과를 noritool.log에 남깁니다
            total = GAUGE_PRESS_COUNT
            if not result.get("activated"):
                log_event("", f"입력 테스트 실패: 창 활성화가 안 돼 키를 보내지 않았습니다. "
                                  f"현재 포그라운드: '{result.get('foreground_after') or '알 수 없음'}'.", level="warning")
                return
            log_event("", f"입력 테스트 결과: 스캔 코드 {result.get('scancode', 0)}/{total}회, "
                              f"VK {result.get('vk', 0)}/{total}회, "
                              f"keyboard {result.get('keyboard', 0)}/{total}회, "
                              f"pyautogui {result.get('pyautogui', 0)}/{total}회, "
                              f"실패 {result.get('failed', 0)}/{total}회")
            if result.get("filled_after") is not None:
                log_event("", f"입력 테스트: 게이지 확인 초록 {result.get('green_after', 0)}개 -> "
                                  f"{'찼습니다' if result.get('filled_after') else '아직 비어 있습니다'}")
            if result.get("foreground_lost"):
                log_event("", f"입력 테스트 중단: 누르는 도중 다른 창('{result.get('lost_to') or '알 수 없음'}')이 "
                                  "앞으로 와서 나머지 키를 보내지 않았습니다.", level="warning")
            if result.get("failed", 0) == total:
                log_event("", "입력 테스트가 모든 방법으로 실패했습니다. 관리자 권한으로 "
                                  "실행했는지 확인하세요 (start_gersang_gui.vbs).", level="warning")

        threading.Thread(target=_run, daemon=True).start()

    def set_status(self, text, color):
        self.pill.config(text=text, bg=color)

    def show_windows(self, n):
        for i, (cell, _var, _pill, _detail, _bar, _prof) in enumerate(self.cells):
            if i < n:
                cell.grid()
            else:
                cell.grid_remove()
        if n == 0:
            self.win_empty.grid()
        else:
            self.win_empty.grid_remove()

    def elapsed(self):
        e = self.accum
        if self.run_start is not None:
            e += time.time() - self.run_start
        return e

    def timer_minutes(self):
        try:
            return max(0, int(self.timer_var.get()))
        except ValueError:
            return 0

    def toggle(self):
        eng = self.engine
        eng.running = not eng.running
        if eng.running:
            self.run_start = time.time()
            self.main_btn.config(text="■  정지 (F8)", bg=RED)
            self.main_btn.bind("<Enter>", lambda e: self.main_btn.config(bg=RED_H))
            self.main_btn.bind("<Leave>", lambda e: self.main_btn.config(bg=RED))
            self.set_status("작동 중", GREEN)
            print("▶ 시작")
        else:
            if self.run_start is not None:
                self.accum += time.time() - self.run_start
                self.run_start = None
            self.main_btn.config(text="▶  시작 (F8)", bg=START)
            self.main_btn.bind("<Enter>", lambda e: self.main_btn.config(bg=START_H))
            self.main_btn.bind("<Leave>", lambda e: self.main_btn.config(bg=START))
            self.set_status("정지", GRAY)
            for _cell, _var, pill, detail, _bar, _prof in self.cells:
                pill.config(text="대기", bg=GRAY)
                detail.config(text="")
                _bar.config(bg=GRAY)
            print("■ 정지")

    def timer_expired(self):
        print(f"종료 타이머 {self.timer_minutes()}분 도달 -> 정지")
        self.toggle()
        try:
            winsound.Beep(1000, 300)
            winsound.Beep(1000, 300)
            winsound.Beep(700, 500)
        except Exception:
            pass
        if self.close_var.get():
            self.root.after(1500, self.close)

    def reset(self):
        self.accum = 0.0
        if self.engine.running:
            self.run_start = time.time()
        self.engine.stats = {"tries": 0, "clicks": 0}
        self.engine.item_total = 0
        self.engine.item_events = 0
        self.engine.battle_done = 0  # v3.0
        self.tries = 0
        self.clicks = 0
        self.set_chip("clicks", "0 / 0")
        self.set_chip("item", "0개 (0회)")
        self.set_chip("battle", "0회")  # v3.0
        print("가동 시간과 카운터를 초기화했습니다")

    def add_log(self, line):
        tag = "muted"
        if "우클릭" in line:
            tag = "ok"
        elif any(k in line for k in ("Traceback", "Error", "오류", "실패", "안 채워")):
            tag = "err"
        elif any(k in line for k in ("전투", "복귀", "게이지", "시작", "정지", "저장", "팝업", "영혼석", "타이머", "미니맵", "커서")):
            tag = "info"
        self.log.config(state="normal")
        self.log.insert("end", f"[{time.strftime('%H:%M:%S')}] {line}\n", tag)
        if int(self.log.index("end-1c").split(".")[0]) > 300:
            self.log.delete("1.0", "50.0")
        self.log.see("end")
        self.log.config(state="disabled")

    def tick(self):
        if self.closed:
            return
        # 단축키
        for name, vks, fn in self.hotkeys:
            now = key_down(*vks)
            if now and not self.prev_keys.get(name, False):
                self.safe(fn)
            self.prev_keys[name] = now

        # 가동 시간 / 종료 타이머
        e = self.elapsed()
        self.set_chip("time", fmt_time(e))
        lim = self.timer_minutes()
        if lim > 0:
            remain = lim * 60 - e
            self.set_chip("left", fmt_time(remain), ORANGE if remain < 60 else TEXT)
            if self.engine.running and remain <= 0:
                self.timer_expired()
        else:
            self.set_chip("left", "끔", MUTED)

        # 정지 중에도 거상 창 개수는 가끔 갱신
        if not self.engine.running and time.time() - self.last_scan > 2:
            self.last_scan = time.time()
            try:
                self.show_windows(len(find_windows()[:MAX_WINDOWS]))
            except Exception:
                pass

        # 엔진에서 온 메시지 처리
        for _ in range(80):
            try:
                item = ui_q.get_nowait()
            except queue.Empty:
                break
            kind = item[0]
            if kind == "log":
                self.add_log(item[1])
            elif kind == "stat":
                if item[1] == "tries":
                    self.tries = item[2]
                elif item[1] == "clicks":
                    self.clicks = item[2]
                self.set_chip("clicks", f"{self.tries} / {self.clicks}")
            elif kind == "item":
                self.set_chip("item", f"{item[1]}개 ({item[2]}회)", GREEN)
            elif kind == "battle_done":  # v3.0
                self.set_chip("battle", f"{item[1]}회", GREEN)
            elif kind == "wcount":
                self.show_windows(item[1])
            elif kind == "wstat":
                _k, idx, text, color, detail = item
                if self.engine.running and idx < len(self.cells):
                    _cell, _var, pill, det, bar, _prof = self.cells[idx]
                    pill.config(text=text, bg=color)
                    det.config(text=detail)
                    # v2.5: 포만감 색줄 — 충분 초록, 낮음 주황, 전투/팝업은 상태색
                    if "포만감 충분" in detail:
                        bar.config(bg=GREEN)
                    elif "포만감 낮음" in detail:
                        bar.config(bg=ORANGE)
                    elif text in ("전투 중", "재개 대기"):
                        bar.config(bg=ORANGE)
                    elif "팝업" in text or "실패" in text:
                        bar.config(bg=RED)
                    elif text == "작동 중":
                        bar.config(bg=GREEN)
                    else:
                        bar.config(bg=GRAY)
            elif kind == "status":
                if self.engine.running:
                    self.set_status(item[1], item[2])
        self.root.after(40, self.tick)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.engine.stop = True
        try:
            save_config()  # v2: 종료할 때 현재 설정을 config.json에 저장
        except Exception:
            pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    try:
        App().run()
    except Exception:
        text = traceback.format_exc()
        try:
            with open("noritool_error.log", "w", encoding="utf-8") as f:
                f.write(text)
        except Exception:
            pass
        ctypes.windll.user32.MessageBoxW(0, "오류가 발생했습니다.\n(noritool_error.log 에도 저장됨)\n\n" + text[-1200:],
                                         "NoriTool 오류", 0x10)


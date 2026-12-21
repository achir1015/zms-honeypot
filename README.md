# 資料助秘蜜罐觀測 https://achir1015.github.io/zms-honeypot/
<img width="995" height="801" alt="資料助秘蜜罐觀測-screenshot" src="https://github.com/user-attachments/assets/2ba9f024-c993-4577-a846-44b99d0a7439" />

一個程式學會「把電腦整理乾淨、守住電腦、看懂駭客」：

| 功能 | 說明 |
|---|---|
| 🧹 釋放空間 | 一鍵分析可清的暫存、瀏覽器快取、資源回收筒、開發工具快取；「誰佔了空間」逐層找、大檔案、重複檔案 |
| 🗑️ 移除程式 | 執行程式自己的解除安裝，再找出留下的資料夾、捷徑、登錄，確認後清掉（資料夾進資源回收筒、登錄先備份） |
| 🦠 掃毒中心 | Microsoft Defender＋KicomAV＋內建規則（偽裝副檔名、RLO 反轉字元、EICAR）；隔離區可還原 |
| 🛡️ 常駐偵測 | 開機自動執行、排程工作、對外連接埠、可疑連線、hosts、Defender 狀態、下載資料夾新檔案，有變化就警示 |
| 🍯 蜜罐實驗室 | 假的 SSH／Telnet／網站／FTP／RDP／MySQL；**只綁本機或虛擬機隔離網路**，自己扮演駭客、模擬全球殭屍網路攻擊、連線重播 |
| 🌏 攻擊地圖 | 自己蜜罐的即時攻擊地圖，加上 Kaspersky、Check Point、FortiGuard、Radware、NETSCOUT、Imperva 即時威脅地圖 |
| 📥 匯入 Cowrie／T-Pot | 讀 cowrie.json 紀錄，統計帳號密碼、指令、來源國家 |
| 🎓 練習模式 | 「虛擬電腦」：清理、解除安裝、病毒、駭客事件都是假的，放心練習 |
| 🔊 語音教學 | 小柯真人語音一步一步示範 |

## ⚠️ 蜜罐安全原則

千萬不要直接把蜜罐暴露在家庭或公司的主內網中；最安全且容易上手的做法，是先在「完全隔離的虛擬機網路」裡搭建並自己模擬攻擊。
家用路由器不要開 DMZ；真的要對外，請用雲端 VPS，並把 T-Pot 管理連接埠（64295／64297）限定只有自己的 IP 能連。

## 平台

- Windows 11（安裝檔，內建 MariaDB、右鍵選單、程式內更新）
- macOS
- 線上版（GitHub Pages，蜜罐模擬、攻擊地圖、匯入 Cowrie、教學）
- iPhone／iPad（線上安裝頁）、Android

## 開發

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
.venv\Scripts\python tools\build_windows.py
```

資料庫：MariaDB（連接埠 3998，資料庫 zms_honeypot），多使用者權限、單一公司。

開發：吳玉柱 先生 與 Claude AI Opus 5.5 ・ MIT 授權

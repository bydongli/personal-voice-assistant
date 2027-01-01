# 小米 Pad 6S Pro 安装与试用

建议先用网页版确认音频和网络，再装 APK 测试“Hey Jarvis”。两种方式都需要 Mac 开机、保持唤醒，并与平板连接同一个可信 Wi-Fi。无需 GCP。首次演示不需要 OpenAI 密钥。

## 1. 在 Mac 上准备服务

第一次使用请在终端进入仓库，按 [README](../README.md) 安装依赖。若当前电脑已经安装过，直接启动即可。

```sh
cd ~/Code/Personal/personal-voice-assistant
scripts/start.sh
```

在 Mac 上打开 http://127.0.0.1:8000，看到「Fictional demo」就可以点击播放。如果关闭终端后服务停止，请运行 `scripts/start.sh --foreground` 并保留该终端。若已开启局域网模式，请使用下方的 HTTPS 地址。演示内容全是虚构的，不能作为真实新闻引用。

## 2. 开启家庭网络访问

在 Mac 的「系统设置 → Wi-Fi → 详细信息 → TCP/IP」查看 IPv4 地址。以下命令中的 192.168.1.25 仅为示例，请换成你自己的地址。使用 OpenSSL 3。

```sh
scripts/stop.sh
scripts/lan.sh 192.168.1.25
scripts/start.sh
```

这一步会更新 .env 的 LAN_HOST 和 PAIR_TOKEN。每次重新运行都会换配对码。若 macOS 弹出网络提示，请仅在可信网络中决定是否允许。无需设置路由器端口转发。

1. 用 USB 把 Mac 项目中的 **data/daywave.crt** 传到平板。只传这个公开证书，绝不要传 .env 或 .key 文件。
2. 在平板「设置」搜索「安装证书」或「CA 证书」。常见路径为「安全 → 加密与凭据 → 安装证书 → CA 证书」。HyperOS 不同版本菜单可能有差异。核对证书 SHA-256 指纹与 Mac 终端显示一致。只信任自己生成的 CA。CA 有权为其他网站签发证书，请妥善保管 Mac 上的私钥，停用后删除平板上的这张 CA。
3. 在 Chrome 输入 `https://192.168.1.25:8443`，地址同样需要替换。若出现安全警告，请检查地址、时间和证书，不要跳过验证。
4. 在 Mac 本地编辑器打开 .env，将 PAIR_TOKEN 等号右边的内容输入平板，点 Pair。不要把配对码发到聊天或截图里。关闭标签页后可能需要重新配对。
5. 可以选择 Chrome 菜单里的「添加到主屏幕」。测试播放、暂停、下一条、切换中文和日语、提问、续播。先用机身扬声器。播放优先使用已缓存的 VoxCPM2 音频，其次使用 Mac 系统语音，最后使用平板离线语音。缺少语音时请安装对应语音包。

## 3. 安装 Android 调试版

从自己的 [Android debug 构建记录](https://github.com/bydongli/personal-voice-assistant/actions/workflows/android.yml) 选择成功的运行，登录 GitHub 后下载 daywave-debug 并解压。构建产物保留 7 天。也可以用已下载的本地 APK。

1. 通过 USB 把 APK 传到平板，用文件管理器打开。仅对本次使用的文件管理器允许“安装未知应用”，安装完毕后关闭该权限。没有在应用商店公开发布。不同 CI 运行可能使用不同调试签名，签名冲突时需先卸载旧调试版，原配对状态会丢失。
2. 打开 Daywave，输入 Mac 的 HTTPS 地址，点 **Open**。配对后确认能播放。建议横屏使用。
3. 点 **Listen**，允许麦克风和通知。第一次授权后再点一次 Listen。系统应显示前台麦克风通知。只有看到 Listening locally 后再说 **“Hey Jarvis, today's news.”**。可把输入框里的唤醒词改成 2 至 5 个英文单词，需在 Vosk 词表内。
4. 命中唤醒词就会关闭本地监听并请求播放，后半句没有单独识别。再次唤醒前要重新点 Listen。点击 **Mute / stop** 会停止监听、语音连接和播放。通知也有停止监听按钮。唤醒前不向云端传音频。
5. 若已自行批准付费并开启 LIVE，可点 **Start voice** 进行连续对话。若希望每次唤醒后直接连入付费语音，可在应用内设置中单独勾选。关闭页面后该偏好不保留。前台实时会话与本地唤醒互斥。普通网页不承诺后台或熄屏监听。
6. HyperOS 如过早结束服务，可检查 Daywave 的通知权限和省电限制，按需允许后台活动。强制停止、重启、系统回收、WebView 冻结或关闭应用均可能中断体验。重新打开并点 Listen。没有自动重启麦克风，也不会强制点亮屏幕。

## 4. 自行构建

需要 JDK 17、Android SDK 35、Build Tools 35、Gradle 8.11.1 和已接受的 Android SDK 许可。将 ANDROID_HOME 指向 SDK，确保 gradle 与 adb 在 PATH 中。

```sh
scripts/android.sh
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
```

如果不使用 USB 调试，直接拷贝 app-debug.apk 即可。Vosk 英语小模型约 40 MB，首次构建从[官方模型库](https://alphacephei.com/vosk/models)下载。无需供应商密钥。调试版信任设备中手动安装的 CA。发布前需要重新设计证书信任、签名、权限说明和配对体验。

## 5. 回家后优先检查

先在 1 米、3 米、5 米分别试 5 次，记录命中次数、误唤醒和延迟。再测试熄屏、拒绝权限、Wi-Fi 中断、来电抢占音频、重启恢复和三语打断。最后连接 JBL 对比回声与延迟。请把实际结果记在[验收表](testing.md)，避免把模拟器或网页测试当成真机结论。

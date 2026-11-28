# 简谱试转：公开音频获取记录（2026-11-14 15:20 Asia/Shanghai）

未登录、未上传、未发布。未开始分轨/转谱，因为拿不到可解码的公开音频。

歌曲：《一张车票一场团圆》
- a 版 4:06（元数据 duration=246.4s）https://suno.com/song/2f9b75ab-af5b-489b-b25d-014da56193d0
- b 版 4:33（元数据 duration=273.92s）https://suno.com/song/3f6779c4-66b7-48ad-ab84-8d85405ea6d0
- 两版公开 API（https://studio-api.prod.suno.com/api/clip/<id>，无需登录）均返回：status=complete，is_public=false，audio_url=https://studio-api.prod.suno.com/api/forbidden

尝试结果：

1. https://cdn1.suno.ai/<id>.mp3 与 cdn2 同类路径：HTTP 403。cdn1 响应体为 CloudFront/S3：MissingKey / Missing Key-Pair-Id query parameter or cookie value。带 Referer 同样 403。
2. 歌曲页与公开 clip JSON 里的 audio_url（studio-api.prod.suno.com/api/forbidden）：GET 返回 HTTP 403，Access Denied。
3. 页内唯一 media_urls：https://d2lwuy8qc234o3.cloudfront.net/1/clip/<id>.m4a（content_type=m4a-opus，delivery=progressive，encoding=1.0.0）。HTTP 200，a 版约 4.3MB，b 版约 4.8MB。但文件无 ftyp/moov/mdat/OggS/ID3 等容器头，全程熵约 7.95，ffmpeg 报 moov atom not found / Invalid data。无法解码。未尝试破解。
4. https://audiopipe.suno.ai/?item_id=<id>：HTTP 403，body 为 {"detail":"Invalid or expired stream URL"}。
5. 相关 init/full/mp3 等 CloudFront 旁路路径：404 或 405，没有可用的 init segment。
6. yt-dlp 对该站点声明不支持，未继续。
7. oembed 只返回 embed 页；embed 页里的音频字段与上面相同（forbidden + 上述 m4a）。

结论：在不登录、不用签名 cookie/密钥的前提下，公开直链拿不到可播放音频。简谱转换未开始。若要继续，需要可播放的本地 wav/mp3（例如在已登录的下沉③处导出后放到本目录），或把歌曲设为可公开播放且能提供未加密直链。

# Credits and model provenance / 致谢与模型来源

- Ultimate Vocal Remover 6 by Anjok07 and the UVR contributors. The worker imports its inference package. Container builds retain the upstream LICENSE and THIRD_PARTY_NOTICES.md in /opt/uvr. A copy of the upstream license is in [UVR-LICENSE.txt](UVR-LICENSE.txt). [Upstream notices](https://github.com/Anjok07/ultimatevocalremovergui/blob/d0b7d2a99c4dbf75258deb40e17877717621d638/THIRD_PARTY_NOTICES.md).
- VR6 Baseline by tsurumeso. The UVR catalogue labels this model MIT and links to the author's repository. The fetcher uses the exact weight mirror specified by UVR6 and checks SHA-256. Review the author release and record the matching weight terms before public deployment. [Original project](https://github.com/tsurumeso/vocal-remover) · [UVR download list](https://github.com/Anjok07/ultimatevocalremovergui/blob/d0b7d2a99c4dbf75258deb40e17877717621d638/uvr6/data/download_checks_uvr6.json).
- UVR-MDX-NET Inst HQ 5, UVR model series. The pinned catalogue does not specify this entry's weight license. Confirm terms with the author before offering this candidate publicly or redistributing its weights. [Model catalogue](https://github.com/Anjok07/ultimatevocalremovergui/blob/d0b7d2a99c4dbf75258deb40e17877717621d638/uvr6/data/model_catalog.json).
- FFmpeg encodes and decodes audio; its Debian package includes license notices. CPU PyTorch, ONNX Runtime and other libraries retain their own licenses.

中文：仓库不附带模型文件。固定上游源码版本、两个权重的下载地址与 SHA-256 校验见 `app/engine.py`、`scripts/fetch_model.py`。UVR 代码许可仅覆盖上游自有代码，模型按各自作者条款使用。

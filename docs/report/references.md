# References

Entries were limited to sources that could be identified precisely. Page ranges are given only where known
with confidence. Before submission, each entry should be checked against the publisher's record and formatted
in the citation style the institution requires.

**[BCD01]** L. D. Brown, T. T. Cai and A. DasGupta, "Interval estimation for a binomial proportion,"
*Statistical Science*, vol. 16, no. 2, pp. 101–133, 2001.

**[BDL+12]** D. J. Bernstein, N. Duif, T. Lange, P. Schwabe and B.-Y. Yang, "High-speed high-security
signatures," *Journal of Cryptographic Engineering*, vol. 2, no. 2, pp. 77–89, 2012.

**[C2PA]** Coalition for Content Provenance and Authenticity, *C2PA Technical Specification*.
https://c2pa.org/specifications/ (consult the current version).

**[CIPA19]** Camera & Imaging Products Association, *CIPA DC-008-2019: Exchangeable image file format for
digital still cameras: Exif Version 2.32*, 2019.

**[Far09]** H. Farid, "Image forgery detection: a survey," *IEEE Signal Processing Magazine*, vol. 26, no. 2,
pp. 16–25, 2009.

**[FSL03]** J. Fridrich, D. Soukal and J. Lukáš, "Detection of copy-move forgery in digital images," in
*Proceedings of the Digital Forensic Research Workshop (DFRWS)*, 2003.

**[ITU92]** ITU-T Recommendation T.81 | ISO/IEC 10918-1, *Information technology – Digital compression and
coding of continuous-tone still images – Requirements and guidelines* (JPEG), 1992.

**[JL17]** S. Josefsson and I. Liusvaara, *Edwards-Curve Digital Signature Algorithm (EdDSA)*, RFC 8032,
Internet Engineering Task Force, January 2017. https://www.rfc-editor.org/rfc/rfc8032

**[KS94]** G. H. Kim and E. H. Spafford, "The design and implementation of Tripwire: a file system integrity
checker," in *Proceedings of the 2nd ACM Conference on Computer and Communications Security (CCS)*, 1994.

**[Kra13]** N. Krawetz, "Kind of like that," *The Hacker Factor Blog*, 2013 (description of the difference
hash, dHash). https://www.hackerfactor.com/blog/

**[LFG06]** J. Lukáš, J. Fridrich and M. Goljan, "Digital camera identification from sensor pattern noise,"
*IEEE Transactions on Information Forensics and Security*, vol. 1, no. 2, pp. 205–214, 2006.

**[NIST15]** National Institute of Standards and Technology, *Secure Hash Standard (SHS)*, FIPS PUB 180-4,
August 2015. https://doi.org/10.6028/NIST.FIPS.180-4

**[NIST23]** National Institute of Standards and Technology, *Digital Signature Standard (DSS)*, FIPS PUB
186-5, February 2023. https://doi.org/10.6028/NIST.FIPS.186-5

**[OWASP]** OWASP Foundation, *File Upload Cheat Sheet*, OWASP Cheat Sheet Series.
https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html

**[Pil]** Pillow contributors, *Pillow documentation* (including decompression bomb protection,
`Image.MAX_IMAGE_PIXELS`). https://pillow.readthedocs.io/

**[RS04]** P. Rogaway and T. Shrimpton, "Cryptographic hash-function basics: definitions, implications, and
separations for preimage resistance, second-preimage resistance, and collision resistance," in *Fast Software
Encryption (FSE 2004)*, Lecture Notes in Computer Science, vol. 3017, Springer, 2004.

**[SBK+17]** M. Stevens, E. Bursztein, P. Karpman, A. Albertini and Y. Markov, "The first collision for full
SHA-1," in *Advances in Cryptology – CRYPTO 2017*, Lecture Notes in Computer Science, vol. 10401, Springer,
2017.

**[W3C03]** World Wide Web Consortium, *Portable Network Graphics (PNG) Specification (Second Edition)*, W3C
Recommendation, 10 November 2003 (also ISO/IEC 15948:2004).

**[Wil27]** E. B. Wilson, "Probable inference, the law of succession, and statistical inference," *Journal of
the American Statistical Association*, vol. 22, no. 158, pp. 209–212, 1927.

## Software used

FastAPI, Starlette, Uvicorn, SQLAlchemy, Pydantic, Pillow, cryptography (pyca), pytest, httpx, React, React
Router, TypeScript, Vite, Tailwind CSS, Lucide, Recharts, Vitest, Playwright, ExifTool (optional), Mermaid
(diagrams) and pandoc (report build). Exact versions are pinned in `backend/requirements*.txt` and
`frontend/package.json`.

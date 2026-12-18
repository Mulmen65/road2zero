# dwg2dxf (LibreDWG 0.13.3)

`dwg2dxf-linux-x86_64.xz` är programmet `dwg2dxf` ur GNU LibreDWG 0.13.3, statiskt länkat för Linux x86_64
(så att det fungerar på Streamlit Community Cloud utan systempaket) och komprimerat med xz. `road2zero/ritning.py`
packar upp det till en temporär mapp och använder det för att översätta DWG-ritningar till DXF.

- Källkod: https://github.com/LibreDWG/libredwg/releases/tag/0.13.3 (libredwg-0.13.3.tar.xz)
- Byggt med `./configure --disable-bindings --disable-docs --disable-shared --enable-static` och
  `make -C programs dwg2dxf LDFLAGS=-all-static`, därefter `strip`.
- Licens: GNU GPL version 3 eller senare, se `COPYING-LibreDWG`. Programmet körs som ett separat program.

På Mac och Windows används i stället `dwg2dxf` eller ODA File Converter om något av dem är installerat, eller en sökväg
i miljövariabeln `R2Z_DWG2DXF`. Annars kan ritningen sparas som DXF i CAD-programmet.

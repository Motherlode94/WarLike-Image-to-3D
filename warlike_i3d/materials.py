"""Non-destructive GLB material inspection and embedded texture extraction."""
import hashlib
import json
import math
from pathlib import Path
import struct

MAX_GLB=512*1024*1024

def read_glb(source):
    source=Path(source)
    if source.stat().st_size>MAX_GLB:
        raise ValueError("GLB exceeds 512 MiB inspection budget")
    raw=source.read_bytes()
    if len(raw)<20 or struct.unpack_from("<4sII",raw)!=(b"glTF",2,len(raw)):
        raise ValueError("Invalid GLB header")
    chunks=[]
    offset=12
    while offset<len(raw):
        if offset+8>len(raw):
            raise ValueError("Truncated chunk")
        size,kind=struct.unpack_from("<I4s",raw,offset)
        offset+=8
        if size%4 or offset+size>len(raw):
            raise ValueError("Invalid chunk length")
        chunks.append((kind,raw[offset:offset+size]))
        offset+=size
    if not chunks or chunks[0][0]!=b"JSON" or len(chunks)!=2 or chunks[1][0]!=b"BIN\x00":
        raise ValueError("Expected self-contained JSON and BIN chunks")
    doc=json.loads(chunks[0][1])
    binary=chunks[1][1]
    if not isinstance(doc,dict) or not isinstance(doc.get("buffers",[]),list):
        raise ValueError("Malformed GLB JSON")
    buffers=doc.get("buffers",[])
    if len(buffers)!=1 or not isinstance(buffers[0],dict) or "uri" in buffers[0] or not isinstance(buffers[0].get("byteLength"),int) or not 0<=buffers[0]["byteLength"]<=len(binary) or len(binary)-buffers[0]["byteLength"]>3:
        raise ValueError("Invalid or external GLB buffer")
    return raw,doc,binary[:buffers[0]["byteLength"]]

def item(items,index,label):
    if type(index) is not int or not 0<=index<len(items):
        raise ValueError("Invalid "+label+" index")
    return items[index]

def image_bytes(doc,binary,image):
    if "uri" in image:
        raise ValueError("External or data URI images are unsupported")
    view=item(doc.get("bufferViews",[]),image.get("bufferView"),"image bufferView")
    start,size=view.get("byteOffset",0),view.get("byteLength")
    if view.get("buffer")!=0 or type(start) is not int or type(size) is not int or start<0 or size<=0 or start+size>len(binary):
        raise ValueError("Image bufferView outside BIN")
    data=binary[start:start+size]
    mime=image.get("mimeType")
    if mime=="image/png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        ext="png"
    elif mime=="image/jpeg" and data.startswith(b"\xff\xd8"):
        ext="jpg"
    elif mime=="image/webp" and len(data)>=12 and data[:4]==b"RIFF" and data[8:12]==b"WEBP":
        ext="webp"
    else:
        raise ValueError("Unsupported or mismatched image format")
    return data,ext

def inspect(source,output=None):
    raw,doc,binary=read_glb(source)
    images=[]
    payloads=[]
    for i,image in enumerate(doc.get("images",[])):
        data,ext=image_bytes(doc,binary,image)
        entry={"index":i,"file":f"texture-{i:03d}.{ext}","mime":image["mimeType"],"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}
        images.append(entry)
        payloads.append(data)
    textures=doc.get("textures",[])
    materials=[]
    def map_info(info,channels):
        if info is None:
            return None
        index=info.get("index")
        texture=item(textures,index,"texture")
        source_index=texture.get("source")
        if "EXT_texture_webp" in texture.get("extensions",{}):
            source_index=texture["extensions"]["EXT_texture_webp"].get("source")
        image=item(images,source_index,"image")
        uv=info.get("texCoord",0)
        if type(uv) is not int or uv<0:
            raise ValueError("Invalid UV set")
        return {"texture":index,"image":source_index,"file":image["file"],"texCoord":uv,"channels":channels,"extensions":info.get("extensions",{})}
    def scalar(value,label,low=0,high=1):
        if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:
            raise ValueError("Invalid "+label)
        return value
    def vector(value,length,label):
        if not isinstance(value,list) or len(value)!=length:
            raise ValueError("Invalid "+label)
        return [scalar(x,label) for x in value]
    for i,m in enumerate(doc.get("materials",[])):
        p=m.get("pbrMetallicRoughness",{})
        alpha=m.get("alphaMode","OPAQUE")
        if alpha not in ("OPAQUE","MASK","BLEND"):
            raise ValueError("Invalid alpha mode")
        materials.append({"index":i,"name":m.get("name",f"Material {i}"),"alphaMode":alpha,
            "alphaCutoff":scalar(m.get("alphaCutoff",.5),"alpha cutoff",0,float("inf")),
            "doubleSided":m.get("doubleSided",False),
            "baseColorFactor":vector(p.get("baseColorFactor",[1,1,1,1]),4,"base color"),
            "metallicFactor":scalar(p.get("metallicFactor",1),"metallic"),
            "roughnessFactor":scalar(p.get("roughnessFactor",1),"roughness"),
            "emissiveFactor":vector(m.get("emissiveFactor",[0,0,0]),3,"emissive"),
            "normalScale":scalar(m.get("normalTexture",{}).get("scale",1),"normal scale",-float("inf"),float("inf")),
            "occlusionStrength":scalar(m.get("occlusionTexture",{}).get("strength",1),"occlusion strength"),
            "maps":{"baseColor":map_info(p.get("baseColorTexture"),"RGBA; RGB sRGB"),
                "metallicRoughness":map_info(p.get("metallicRoughnessTexture"),"G roughness, B metallic; linear"),
                "normal":map_info(m.get("normalTexture"),"RGB; linear"),
                "occlusion":map_info(m.get("occlusionTexture"),"R; linear"),
                "emissive":map_info(m.get("emissiveTexture"),"RGB sRGB")},
            "extensions":m.get("extensions",{})})
    missing_uv=[]
    for mi,mesh in enumerate(doc.get("meshes",[])):
        for pi,primitive in enumerate(mesh.get("primitives",[])):
            if "material" not in primitive:
                continue
            material=item(materials,primitive["material"],"material")
            for name,mapping in material["maps"].items():
                if mapping is None:
                    continue
                uv=mapping["extensions"].get("KHR_texture_transform",{}).get("texCoord",mapping["texCoord"])
                if f"TEXCOORD_{uv}" not in primitive.get("attributes",{}):
                    missing_uv.append({"mesh":mi,"primitive":pi,"map":name,"texCoord":uv})
    result={"source_sha256":hashlib.sha256(raw).hexdigest(),"images":images,"materials":materials,
        "missing_uv":missing_uv,"extensionsRequired":doc.get("extensionsRequired",[]),
        "status":"inspection-only","limitations":["Image signatures checked, not pixel decoding","No full glTF conformance or rendered appearance certification"]}
    if output is not None:
        folder=Path(output)
        folder.mkdir(parents=True,exist_ok=False)
        for entry,data in zip(images,payloads):
            (folder/entry["file"]).write_bytes(data)
        (folder/"materials.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result

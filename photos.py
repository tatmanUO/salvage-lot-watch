"""Read only explicitly supplied source sizes; cache metadata, never image bytes."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import urllib.request
from inventory import photo_url, gallery_url

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not gallery_url(newurl): raise ValueError('Unexpected gallery redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def valid_photos(photos):
    if not isinstance(photos,list):return []
    result=[]
    for photo in photos[:100]:
        if not isinstance(photo,dict):continue
        sizes={key:photo_url(photo.get(key)) for key in ('thumbnail','standard','high')}
        best=sizes.get('standard') or sizes.get('high') or sizes.get('thumbnail')
        if best:result.append({key:value or best for key,value in sizes.items()})
    return result


def preserve(storage,lot,url,data,insert_only=False):
    key=hashlib.sha256(url.encode()).hexdigest()
    record={'gallery_url':url,'lot_id':lot.get('_id') or lot.get('lot_number'),'photos':valid_photos(data['photos']),'notice':data.get('notice'),'saved_at':datetime.now(timezone.utc)}
    storage.photo_manifests.update_one({'_id':key},{'$setOnInsert' if insert_only else '$set':record},upsert=True)


def gallery(db, lot, storage=None):
    if storage is None:storage=db
    inline=lot.get('photo_manifest') or {}
    if lot.get('archived_at') and valid_photos(inline.get('photos')):return {'photos':valid_photos(inline['photos']),'notice':inline.get('notice')}

    fallback = [{'thumbnail':lot.get('thumbnail_url'), 'standard':lot.get('thumbnail_url'), 'high':lot.get('thumbnail_url')} ] if lot.get('thumbnail_url') else []
    url = gallery_url(lot.get('gallery_url'))
    if not url: return {'photos':fallback, 'notice':'Only the feed thumbnail is available.'}
    key = hashlib.sha256(url.encode()).hexdigest()
    saved=storage.photo_manifests.find_one({'_id':key})
    if lot.get('archived_at') and saved and valid_photos(saved.get('photos')):return {'photos':valid_photos(saved['photos']),'notice':saved.get('notice')}
    cached=db.photo_cache.find_one({'_id':key})
    if cached and valid_photos(cached.get('photos')) and (lot.get('archived_at') or cached.get('expires_at',datetime.min.replace(tzinfo=timezone.utc))>datetime.now(timezone.utc)):
        preserve(storage,lot,url,cached,insert_only=True)
        return {'photos':valid_photos(cached['photos']),'notice':cached.get('notice')}

    try:
        with urllib.request.build_opener(SafeRedirect()).open(url,timeout=8) as response:
            data = json.loads(response.read(2_000_000))
        images = []
        for entry in sorted(data.get('lotImages',[]),key=lambda x:x.get('sequence',0))[:100]:
            image = {}
            for link in entry.get('link',[]):
                if link.get('isEngineSound') or link.get('isBlurred'): continue
                address = photo_url((link.get('url') or '').strip())
                if not address: continue
                role = 'thumbnail' if link.get('isThumbNail') else 'high' if link.get('isHdImage') else 'standard'
                image[role] = address
            if image:
                best = image.get('standard') or image.get('high') or image.get('thumbnail')
                images.append({'thumbnail':image.get('thumbnail') or best,'standard':image.get('standard') or image.get('thumbnail') or best,'high':image.get('high') or best})
        if not images: raise ValueError('No photographs')
        notice = 'Some source sizes are unavailable; the best supplied size is used.' if any(len(set(x.values()))<3 for x in images) else None
        db.photo_cache.replace_one({'_id':key},{'_id':key,'photos':images,'notice':notice,'expires_at':datetime.now(timezone.utc)+timedelta(days=1)},upsert=True)
        preserve(storage,lot,url,{'photos':images,'notice':notice})
        return {'photos':images,'notice':notice}
    except Exception:
        if saved and valid_photos(saved.get('photos')):return {'photos':valid_photos(saved['photos']),'notice':'Using the saved source gallery. Copart no longer supplies fresh gallery metadata.'}
        return {'photos':fallback,'notice':'Source gallery is temporarily unavailable; showing the feed thumbnail where available.'}

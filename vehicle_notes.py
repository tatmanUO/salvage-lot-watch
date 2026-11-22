"""Private per-account notes that remain attached to a lot across inventory changes."""
import hashlib
from flask import g,jsonify,request
from accounts import now,require_user

def register(app,db_getter,lots_getter):
    @app.get('/api/vehicle-notes')
    @require_user()
    def note_flags():
        values=request.args.get('lots','').split(',')
        if set(request.args)!={'lots'} or len(request.args.getlist('lots'))!=1 or not 1<=len(values)<=100 or any(not value or len(value)>80 for value in values):return jsonify(error='Provide up to 100 lot numbers'),400
        return jsonify(items=[{'lot_id':item['lot_id'],'updated_at':item['updated_at']} for item in db_getter().vehicle_notes.find({'owner':g.user['_id'],'lot_id':{'$in':values}},{'lot_id':1,'updated_at':1})])

    @app.route('/api/vehicle-notes/<lot_id>',methods=['GET','PUT','DELETE'])
    @require_user()
    def note(lot_id):
        if not 1<=len(lot_id)<=80:return jsonify(error='Invalid lot number'),400
        db=db_getter();query={'owner':g.user['_id'],'lot_id':lot_id};existing=db.vehicle_notes.find_one(query)
        if request.method=='DELETE':db.vehicle_notes.delete_one(query);return '',204
        if request.method=='GET':return jsonify(lot_id=lot_id,text=existing.get('text','') if existing else '',updated_at=existing.get('updated_at') if existing else None)
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'text'} or not isinstance(body['text'],str) or len(body['text'])>10000:return jsonify(error='Provide a note up to 10,000 characters'),400
        from lot_archive import find_lot
        if not existing and not find_lot(lots_getter(),lot_id)[0]:return jsonify(error='Vehicle not found'),404
        text=body['text'].strip()
        if not text:db.vehicle_notes.delete_one(query);return jsonify(lot_id=lot_id,text='',updated_at=None)
        instant=now();identifier=hashlib.sha256((g.user['_id']+':'+lot_id).encode()).hexdigest()
        db.vehicle_notes.update_one({'_id':identifier},{'$set':{**query,'text':text,'updated_at':instant}},upsert=True)
        return jsonify(lot_id=lot_id,text=text,updated_at=instant)

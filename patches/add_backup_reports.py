from pathlib import Path
import re

main = Path("project/app/src/main/java/com/doodhkhata/app/MainActivity.java")
s = main.read_text()

# Keep all reporting functions, but present them from one Reports dropdown.
for line in [
    'page.addView(button("Monthly bill & date-wise records",()->showBills()));',
    'page.addView(button("Edit all saved records",()->showAllRecords()));',
    'page.addView(button("Consumption charts",()->showCharts()));',
    'page.addView(button("Export monthly CSV / PDF",()->chooseExport()));',
    'page.addView(button("Backup database (CSV)",()->exportCsv(true)));'
]:
    s = s.replace(line, "")

anchor = 'page.addView(button("SEND ORDER ON WHATSAPP",()->sendWhatsApp()));'
if anchor not in s:
    anchor = 'page.addView(button("SEND ORDER ON WHATSAPP",()->sendWhatsApp()));'
if 'showReportsMenu()' not in s:
    if anchor not in s:
        raise SystemExit("Could not find the WhatsApp button to place Reports and Backup controls.")
    s = s.replace(anchor, anchor + '''
        page.addView(button("REPORTS  ▼",()->showReportsMenu()));
        page.addView(button("BACKUP & RESTORE",()->showBackupRestore()));''', 1)

if 'void showReportsMenu()' not in s:
    methods = r"""
    static final int REQ_BACKUP_EXPORT = 7101;
    static final int REQ_BACKUP_IMPORT = 7102;

    void showReportsMenu(){
        String[] items={"Monthly bill & date-wise records","Edit all saved records","Consumption charts","Export monthly CSV / PDF"};
        new AlertDialog.Builder(this).setTitle("Reports").setItems(items,(dialog,which)->{
            if(which==0)showBills();
            else if(which==1)showAllRecords();
            else if(which==2)showCharts();
            else chooseExport();
        }).show();
    }

    void showBackupRestore(){
        base("Backup & Restore");
        page.addView(text("Create a complete backup of milk entries, payment status, current settings and all historical milk rates. Save it to your phone and restore it whenever required.",15,false));
        page.addView(button("CREATE BACKUP FILE",()->startBackupExport()));
        page.addView(button("RESTORE FROM BACKUP FILE",()->startBackupImport()));
        page.addView(button("Back to Home",()->showHome()));
    }

    void startBackupExport(){
        try{
            Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("application/json");
            i.putExtra(Intent.EXTRA_TITLE,"DoodhKhata-Backup-"+new SimpleDateFormat("yyyyMMdd-HHmmss",Locale.US).format(new Date())+".json");
            startActivityForResult(i,REQ_BACKUP_EXPORT);
        }catch(Exception e){msg("Could not open file saver: "+e.getMessage());}
    }

    void startBackupImport(){
        try{
            Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("*/*");
            i.putExtra(Intent.EXTRA_MIME_TYPES,new String[]{"application/json","text/csv","text/comma-separated-values"});
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivityForResult(i,REQ_BACKUP_IMPORT);
        }catch(Exception e){msg("Could not open file picker: "+e.getMessage());}
    }

    org.json.JSONObject createBackupJson() throws Exception{
        org.json.JSONObject root=new org.json.JSONObject();
        root.put("format","DoodhKhataBackup");
        root.put("version",1);
        root.put("created_at",new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss",Locale.US).format(new Date()));

        org.json.JSONArray orders=new org.json.JSONArray();
        Cursor c=db.getReadableDatabase().rawQuery("SELECT date,reg_qty,cow_qty,payment FROM orders ORDER BY date",null);
        while(c.moveToNext()){
            org.json.JSONObject row=new org.json.JSONObject();
            row.put("date",c.getString(0)); row.put("reg_qty",c.getDouble(1));
            row.put("cow_qty",c.getDouble(2)); row.put("payment",c.getString(3));
            orders.put(row);
        }
        c.close();

        org.json.JSONArray settings=new org.json.JSONArray();
        c=db.getReadableDatabase().rawQuery("SELECT key,value FROM settings ORDER BY key",null);
        while(c.moveToNext()){
            org.json.JSONObject row=new org.json.JSONObject();
            row.put("key",c.getString(0)); row.put("value",c.getString(1)); settings.put(row);
        }
        c.close();

        org.json.JSONArray rates=new org.json.JSONArray();
        c=db.getReadableDatabase().rawQuery("SELECT start_date,reg_rate,cow_rate FROM rates ORDER BY start_date,id",null);
        while(c.moveToNext()){
            org.json.JSONObject row=new org.json.JSONObject();
            row.put("start_date",c.getString(0)); row.put("reg_rate",c.getDouble(1));
            row.put("cow_rate",c.getDouble(2)); rates.put(row);
        }
        c.close();

        root.put("orders",orders); root.put("settings",settings); root.put("rates",rates);
        return root;
    }

    void saveBackupToUri(Uri uri){
        try{
            OutputStream out=getContentResolver().openOutputStream(uri);
            if(out==null)throw new Exception("Unable to open the selected file");
            OutputStreamWriter writer=new OutputStreamWriter(out,"UTF-8");
            writer.write(createBackupJson().toString(2));
            writer.flush(); writer.close();
            msg("Complete backup saved successfully.");
        }catch(Exception e){msg("Backup failed: "+e.getMessage());}
    }

    String readBackupFromUri(Uri uri) throws Exception{
        InputStream in=getContentResolver().openInputStream(uri);
        if(in==null)throw new Exception("Unable to read the selected file");
        BufferedReader reader=new BufferedReader(new InputStreamReader(in,"UTF-8"));
        StringBuilder b=new StringBuilder(); String line;
        while((line=reader.readLine())!=null)b.append(line).append('\\n');
        reader.close(); return b.toString();
    }

    void confirmRestore(Uri uri){
        new AlertDialog.Builder(this)
            .setTitle("Restore backup?")
            .setMessage("This will replace milk records in this new app. A complete Doodh Khata JSON backup also restores rates and settings. An older CSV backup restores milk entries and dated rates. Continue only if you want to replace the new app's current records.")
            .setNegativeButton("Cancel",null)
            .setPositiveButton("Restore",(dialog,which)->{
                try{
                    String raw=readBackupFromUri(uri).trim();
                    if(raw.startsWith("{"))restoreBackupJson(new org.json.JSONObject(raw));
                    else restoreLegacyCsv(raw);
                    showHome();msg("Backup restored successfully.");
                }catch(Exception e){msg("Restore failed. Existing data was not changed: "+e.getMessage());}
            }).show();
    }

    void restoreLegacyCsv(String csv) throws Exception{
        String[] lines=csv.split("\\r?\\n");
        SQLiteDatabase w=db.getWritableDatabase();
        w.beginTransaction();
        int imported=0; String latestDate=""; double latestRegular=76,latestCow=84;
        try{
            w.delete("orders",null,null); w.delete("rates",null,null);
            for(String line:lines){
                if(line.trim().isEmpty() || line.trim().toLowerCase(Locale.US).startsWith("date,"))continue;
                String[] v=line.split(",",-1);
                if(v.length<7)throw new Exception("CSV backup format is not recognised.");
                String date=v[0].trim();
                if(!date.matches("\\d{4}-\\d{2}-\\d{2}"))throw new Exception("Invalid date in CSV backup: "+date);
                double rq=Double.parseDouble(v[1].trim()), rr=Double.parseDouble(v[2].trim());
                double cq=Double.parseDouble(v[3].trim()), cr=Double.parseDouble(v[4].trim());
                ContentValues order=new ContentValues();order.put("date",date);order.put("reg_qty",rq);order.put("cow_qty",cq);order.put("payment",v[6].trim().isEmpty()?"Unpaid":v[6].trim());
                w.insertOrThrow("orders",null,order);
                ContentValues rate=new ContentValues();rate.put("start_date",date);rate.put("reg_rate",rr);rate.put("cow_rate",cr);
                w.insert("rates",null,rate);
                if(date.compareTo(latestDate)>=0){latestDate=date;latestRegular=rr;latestCow=cr;}
                imported++;
            }
            if(imported==0)throw new Exception("No milk records were found in this CSV file.");
            ContentValues sr=new ContentValues();sr.put("key","regular_rate");sr.put("value",String.valueOf(latestRegular));w.insertWithOnConflict("settings",null,sr,SQLiteDatabase.CONFLICT_REPLACE);
            ContentValues sc=new ContentValues();sc.put("key","cow_rate");sc.put("value",String.valueOf(latestCow));w.insertWithOnConflict("settings",null,sc,SQLiteDatabase.CONFLICT_REPLACE);
            w.setTransactionSuccessful();
        }finally{w.endTransaction();}
    }

    void restoreBackupJson(org.json.JSONObject root) throws Exception{
        if(!"DoodhKhataBackup".equals(root.optString("format")) || root.optInt("version",0)!=1)
            throw new Exception("This is not a supported Doodh Khata backup.");
        org.json.JSONArray orders=root.getJSONArray("orders");
        org.json.JSONArray settings=root.getJSONArray("settings");
        org.json.JSONArray rates=root.getJSONArray("rates");
        SQLiteDatabase w=db.getWritableDatabase();
        w.beginTransaction();
        try{
            w.delete("orders",null,null); w.delete("settings",null,null); w.delete("rates",null,null);
            for(int i=0;i<orders.length();i++){
                org.json.JSONObject row=orders.getJSONObject(i);
                String date=row.getString("date");
                if(date.trim().isEmpty())throw new Exception("A backup record has no date.");
                ContentValues v=new ContentValues();
                v.put("date",date); v.put("reg_qty",row.getDouble("reg_qty"));
                v.put("cow_qty",row.getDouble("cow_qty")); v.put("payment",row.optString("payment","Unpaid"));
                w.insertOrThrow("orders",null,v);
            }
            for(int i=0;i<settings.length();i++){
                org.json.JSONObject row=settings.getJSONObject(i);
                ContentValues v=new ContentValues(); v.put("key",row.getString("key")); v.put("value",row.optString("value",""));
                w.insertOrThrow("settings",null,v);
            }
            for(int i=0;i<rates.length();i++){
                org.json.JSONObject row=rates.getJSONObject(i);
                ContentValues v=new ContentValues(); v.put("start_date",row.getString("start_date"));
                v.put("reg_rate",row.getDouble("reg_rate")); v.put("cow_rate",row.getDouble("cow_rate"));
                w.insertOrThrow("rates",null,v);
            }
            w.setTransactionSuccessful();
        }finally{w.endTransaction();}
    }

    @Override
    protected void onActivityResult(int requestCode,int resultCode,Intent data){
        super.onActivityResult(requestCode,resultCode,data);
        if(resultCode!=RESULT_OK || data==null || data.getData()==null)return;
        Uri uri=data.getData();
        if(requestCode==REQ_BACKUP_EXPORT)saveBackupToUri(uri);
        else if(requestCode==REQ_BACKUP_IMPORT)confirmRestore(uri);
    }
"""
    marker = "    void showSettings(){"
    if marker not in s:
        raise SystemExit("Could not find settings method to add Backup & Restore functions.")
    s = s.replace(marker, methods + "\n" + marker, 1)

# Give the separate install a clear launcher name so the existing app remains untouched.
manifest = Path("project/app/src/main/AndroidManifest.xml")
manifest_text = manifest.read_text()
manifest_text = manifest_text.replace('android:label="Doodh Khata"', 'android:label="Doodh Khata (New)"')
manifest.write_text(manifest_text)

main.write_text(s)
print("Added a Reports dropdown, complete JSON Backup & Restore, and legacy CSV restore.")

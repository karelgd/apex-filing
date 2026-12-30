"""C9-only intake pinned to the user's I-765, edition 08/21/25."""
from functools import lru_cache
import json
from pathlib import Path

CODE = 'I-765-C9-20250821'
LABEL = 'i765 C9-only v.08.21.2025'
ASSETS = Path(__file__).parent / 'assets' / 'managed_forms'


@lru_cache(maxsize=1)
def catalogue():
    return json.loads((ASSETS/'i765-c9-20250821.json').read_text(encoding='utf-8'))


def field(page, leaf):
    return next(f for f in catalogue()['fields'] if f['page']==page and f['leaf']==leaf)


def button(page, leaf):
    f=field(page,leaf)
    return f['name'],next(s for s in f['states'] if s!='/Off')


def unit_field(page, stem, kind):
    # This PDF's unit export values are mislabeled; its printed columns are Apt/Ste/Flr.
    fields=sorted([f for f in catalogue()['fields'] if f['page']==page and f['leaf'].startswith(stem+'[')],key=lambda f:f['rect'][0])
    if len(fields)!=3:raise ValueError('The pinned I-765 unit fields changed.')
    return fields[('Apartment','Suite','Floor').index(kind)]


@lru_cache(maxsize=1)
def schema():
    groups, questions=[],[]
    current=None
    def group(key,en,es,page=1,when=None):
        nonlocal current
        current=dict(key=key,en=en,es=es,page=page,when=when or {})
        groups.append(current)
    def add(key,en,es,target=None,kind='text',choices=None,when=None,**extra):
        f=field(*target) if target else None
        q=dict(key=key,en=en,es=es,page=f['page'] if f else current['page'],group=current['key'],
            kind=kind,choices=choices or [],when=when or {},fields=[f['name']] if f else [],
            maxlen=f['maxlen'] if f else 0,format='',**extra)
        questions.append(q)
        return q
    def select(key,en,es,options,when=None,**extra):
        choices=[]
        for value,label_es,target in options:
            choice=dict(value=value,en=value,es=label_es)
            if target:
                choice['field'],choice['state']=button(*target)
            choices.append(choice)
        return add(key,en,es,kind='select',choices=choices,when=when,**extra)
    def yesno(key,en,es,page=None,stem=None,**extra):
        return select(key,en,es,[(v,e,(page,f'{stem}[{i}]') if stem else None)
            for i,v,e in [(0,'No','No'),(1,'Yes','Sí')]],**extra)
    def names(prefix,leaves,when=None,block=None):
        for suffix,leaf,en,es in zip(('last','first','middle'),leaves,
            ('Last names (include both, if applicable)','First name','Middle name (if any)'),
            ('Apellidos (incluya ambos, si tiene dos)','Primer nombre','Segundo nombre (si tiene)')):
            add(prefix+'_'+suffix,en,es,(1,leaf) if leaf else None,when=when,block=block,optional=suffix=='middle')
    def address(prefix,street,stem,care=False):
        if care:add(prefix+'_care','In care of (if any)','A nombre de (si aplica)',(2,'Line4a_InCareofName[0]'),optional=True)
        for suffix,leaf,en,es in [('street',street,'Street address','Dirección'),
            ('city',stem+'_CityOrTown[0]','City','Ciudad'),('state',stem+'_State[0]','State','Estado'),
            ('zip',stem+'_ZipCode[0]','ZIP code','Código postal')]:
            q=add(prefix+'_'+suffix,en,es,(2,leaf));q['format']='state' if suffix=='state' else 'zip' if suffix=='zip' else ''
        select(prefix+'_unit_type','Unit type (if any)','Tipo de unidad (si tiene)',[
            (en,es,(2,unit_field(2,stem+'_Unit',en)['leaf'])) for en,es in [('Apartment','Apartamento'),('Suite','Suite'),('Floor','Piso')]],optional=True)
        add(prefix+'_unit','Apartment / suite / floor number (if any)','Número de apartamento / suite / piso (si tiene)',(2,stem+'_AptSteFlrNumber[0]'),optional=True)

    group('application','Your application','Su solicitud')
    select('reason','What are you applying for?','¿Qué está solicitando?',[
        ('Initial permission','Permiso inicial',(1,'Part1_Checkbox[0]')),
        ('Replacement','Reemplazo',(1,'Part1_Checkbox[1]')),
        ('Renewal','Renovación',(1,'Part1_Checkbox[2]'))])
    yesno('previous_i765','Have you previously filed Form I-765?','¿Ha solicitado antes un permiso de trabajo con el formulario I-765?',2,'Line19_Checkbox')
    group('identity','Your legal name','Su nombre legal')
    names('name',['Line1a_FamilyName[0]','Line1b_GivenName[0]','Line1c_MiddleName[0]'])
    yesno('other_names','Have you ever used another name?','¿Ha usado otros nombres?')
    add('alias_count','How many other names have you used?','¿Cuántos otros nombres ha usado?',kind='number',when={'other_names':'Yes'},minimum=1,maximum=10)
    group('aliases','Other names you have used','Otros nombres que ha usado',1,{'other_names':'Yes'})
    for row in range(1,11):
        leaves=[f'Line2{x}_{label}[0]' for x,label in [('a','FamilyName'),('b','GivenName'),('c','MiddleName')]] if row==1 else [f'Line3{x}_{label}[{row-2}]' for x,label in [('a','FamilyName'),('b','GivenName'),('c','MiddleName')]] if row<=3 else [None]*3
        names(f'alias{row}',leaves,when={'alias_count':{'at_least':row}},block=f'Other name {row} / Otro nombre {row}')
    group('mailing','Your U.S. mailing address','Su dirección postal en Estados Unidos',2)
    address('mail','Line4b_StreetNumberName[0]','Pt2Line5',care=True)
    yesno('mail_same','Is this also your physical address?','¿Esta es también la dirección donde vive?',2,'Part2Line5_Checkbox')
    group('physical','Your U.S. physical address','Su dirección física en Estados Unidos',2,{'mail_same':'No'})
    address('physical','Pt2Line7_StreetNumberName[0]','Pt2Line7')
    group('identifiers','Your identification numbers','Sus números de identificación',2)
    for key,target,en,es,fmt in [
        ('alien','Line7_AlienNumber[0]','A-number, without the letter A (if any)','Número de extranjero, sin la letra A (si tiene)','alien'),
        ('uscis_account','Line8_ElisAccountNumber[0]','USCIS online account number (if any)','Número de cuenta en línea de USCIS (si tiene)','account'),
        ('ssn','Line12b_SSN[0]','Social Security number (if known)','Número de Seguro Social (si lo conoce)','ssn')]:
        q=add(key,en,es,(2,target),optional=True);q['format']=fmt
    group('birth','Birth and personal information','Nacimiento y datos personales',3)
    for key,leaf,en,es in [('birth_city','Line18a_CityTownOfBirth[0]','City / town of birth','Ciudad / pueblo de nacimiento'),
        ('birth_state','Line18b_CityTownOfBirth[0]','State / province of birth','Estado / provincia de nacimiento'),
        ('birth_country','Line18c_CountryOfBirth[0]','Country of birth','País de nacimiento'),
        ('dob','Line19_DOB[0]','Date of birth (MM/DD/YYYY)','Fecha de nacimiento (MM/DD/AAAA)')]:
        q=add(key,en,es,(3,leaf));q['format']='date' if key=='dob' else ''
    select('sex','Sex','Sexo',[('Female','Femenino',(2,'Line9_Checkbox[0]')),('Male','Masculino',(2,'Line9_Checkbox[1]'))])
    select('marital','Marital status','Estado civil',[(en,es,(2,f'Line10_Checkbox[{i}]')) for i,en,es in [(0,'Widowed','Viudo/a'),(1,'Divorced','Divorciado/a'),(2,'Single','Soltero/a'),(3,'Married','Casado/a')]])
    group('citizenship','Your citizenships','Sus ciudadanías',2)
    add('citizenship_count','How many citizenships or nationalities do you currently have?','¿Cuántas ciudadanías o nacionalidades tiene actualmente?',kind='number',minimum=1,maximum=10)
    for row in range(1,11):
        add(f'citizenship{row}',f'Country {row}',f'País {row}',(2,f'Line17{"a" if row==1 else "b"}_CountryOfBirth[0]') if row<=2 else None,when={'citizenship_count':{'at_least':row}})
    group('arrival','Your most recent U.S. arrival','Su última entrada a Estados Unidos',3)
    for key,leaf,en,es,fmt,optional in [
        ('i94','Line20a_I94Number[0]','I-94 number (if any)','Número de I-94 (si tiene)','i94',True),
        ('passport','Line20b_Passport[0]','Most recently issued passport number (if any)','Número del pasaporte emitido más recientemente (si tiene)','',True),
        ('travel_document','Line20c_TravelDoc[0]','Travel document number (if any)','Número de documento de viaje (si tiene)','',True),
        ('passport_country','Line20d_CountryOfIssuance[0]','Country that issued the passport / travel document (if any)','País que emitió el pasaporte / documento de viaje (si tiene)','',True),
        ('passport_expiry','Line20e_ExpDate[0]','Passport / travel document expiration (MM/DD/YYYY, if any)','Vencimiento del pasaporte / documento de viaje (MM/DD/AAAA, si tiene)','date',True),
        ('arrival_date','Line21_DateOfLastEntry[0]','Last U.S. arrival date (MM/DD/YYYY)','Fecha de su última entrada a Estados Unidos (MM/DD/AAAA)','date',False),
        ('arrival_place','place_entry[0]','Place of last U.S. arrival (city / port of entry)','Lugar de su última entrada a Estados Unidos (ciudad / puerto)','',False),
        ('arrival_status','Line23_StatusLastEntry[0]','Immigration status at last arrival (as shown on your documents)','Estatus migratorio al entrar (como aparece en sus documentos)','',False),
        ('current_status','Line24_CurrentStatus[0]','Current immigration status, if known','Estatus migratorio actual, si lo conoce','',True),
        ('sevis','Line26_SEVISnumber[0]','SEVIS number, without N- (if any)','Número SEVIS, sin N- (si tiene)','sevis',True)]:
        q=add(key,en,es,(3,leaf),optional=optional);q['format']=fmt
    group('contact','Your contact information','Sus datos de contacto',4)
    for key,leaf,en,es,fmt,optional in [
        ('phone','Pt3Line3_DaytimePhoneNumber1[0]','Daytime U.S. telephone number','Número de teléfono de Estados Unidos','phone',False),
        ('mobile','Pt3Line4_MobileNumber1[0]','Mobile number, if different (optional)','Número de celular, si es diferente (opcional)','phone',True),
        ('email','Pt3Line5_Email[0]','Email address (if any)','Correo electrónico (si tiene)','email',True)]:
        q=add(key,en,es,(4,leaf),optional=optional);q['format']=fmt
    return dict(groups=groups,questions=questions)


def office_defaults(agency_id):
    values={field(3,'section_1[0]')['name']:'c',field(3,'section_2[0]')['name']:'9'}
    if agency_id!=1:
        return values
    for page,leaf,value in [
        (3,'section_1[0]','c'),(3,'section_2[0]','9'),
        (4,'Pt3Line1b_Language[0]','Spanish'),(4,'Pt3Line2_RepresentativeName[0]','Karel Gonzalez Duardo'),
        (4,'Pt4Line1a_InterpreterFamilyName[0]','Gonzalez Duardo'),(4,'Pt4Line1b_InterpreterGivenName[0]','Karel'),
        (4,'Pt4Line2_InterpreterBusinessorOrg[0]','OCSLLC'),(5,'Part4_NameofLanguage[0]','Spanish'),
        (5,'Pt4Line4_InterpreterDaytimeTelephone[0]','3059128613'),
        (5,'Pt5Line1a_PreparerFamilyName[0]','Gonzalez Duardo'),(5,'Pt5Line1b_PreparerGivenName[0]','Karel'),
        (5,'Pt5Line2_BusinessName[0]','OCSLLC'),(5,'Pt5Line4_DaytimePhoneNumber1[0]','3059128613')]:
        values[field(page,leaf)['name']]=value
    for prefix in ('Pt5Line3','Pt6Line3'):
        for suffix,value in [('a_StreetNumberName','3700 W 16th AVE'),('b_AptSteFlrNumber','240U'),
            ('c_CityOrTown','Hialeah'),('d_State','FL'),('e_ZipCode','33012'),('h_Country','USA')]:
            values[field(5,prefix+suffix+'[0]')['name']]=value
        f=unit_field(5,prefix+'b_Unit','Suite')
        name,state=button(5,f['leaf']);values[name]=state
    for target in [(4,'Pt3Line1Checkbox[0]'),(4,'Part3_Checkbox[0]'),(6,'Part5Line7_Checkbox[0]')]:
        name,state=button(*target);values[name]=state
    return values

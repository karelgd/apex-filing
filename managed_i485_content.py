"""Curated bilingual CAA intake; mappings pinned to the supplied 09/18/26 PDF."""
import json
from functools import lru_cache
from pathlib import Path
import re

CODE = 'I-485-CAA-20260918'
LABEL = 'i485 CAA v.09.18.2026'
ASSETS = Path(__file__).parent / 'assets' / 'managed_forms'
MAX_ROWS = 15


@lru_cache(maxsize=1)
def catalogue():
    return json.loads((ASSETS/'i485-caa-20260918.json').read_text(encoding='utf-8'))


def pdf_field(page, leaf):
    return next(f for f in catalogue()['fields'] if f['page'] == page and f['leaf'] == leaf)


def button_choices(page, stem, labels=None):
    fields = [f for f in catalogue()['fields'] if f['page'] == page and f['leaf'].startswith(stem+'[')]
    choices = []
    for field in fields:
        state = next(s for s in field['states'] if s != '/Off')
        en, es = labels[state] if labels else (('Yes', 'Sí') if state == '/Y' else ('No', 'No'))
        choices.append(dict(value=en, en=en, es=es, field=field['name'], state=state))
    assert choices
    return choices


@lru_cache(maxsize=1)
def schema():
    groups, questions = [], []
    current = None

    def group(key, en, es, page=1, when=None):
        nonlocal current
        current = dict(key=key, en=en, es=es, page=page, when=when or {}, fields=[])
        groups.append(current)

    def add(key, en, es, target=None, kind='text', choices=None, when=None, **extra):
        item = dict(key=key, en=en, es=es, page=current['page'], group=current['key'],
                    kind=kind, choices=choices or [], when=when or {}, fields=[], **extra)
        if target:
            field = pdf_field(*target)
            item['fields'] = [field['name']]
            item['page'] = field['page']
            item['maxlen'] = field['maxlen']
        questions.append(item)
        current['fields'].append(key)
        return item

    def yesno(key, en, es, page=None, stem=None, **extra):
        return add(key,en,es,kind='select',choices=button_choices(page,stem) if stem else [dict(value='Yes',en='Yes',es='Sí'),dict(value='No',en='No',es='No')], **extra)

    def names(prefix, page, stems, when=None, block=None):
        for key,leaf,en,es in zip(('last','first','middle'),stems,
                ('Last name(s)', 'First name', 'Middle name (if any)'),
                ('Apellidos (incluya ambos, si tiene dos)', 'Primer nombre', 'Segundo nombre (si tiene)')):
            add(prefix+'_'+key,en,es,(page,leaf) if leaf else None,when=when,block=block,
                optional=key=='middle')

    def address(prefix, page, leaves=None, when=None, block=None, dates=False):
        labels=[('street','Street address','Dirección'),('unit','Apartment / suite / floor (if any)','Apartamento / suite / piso (si tiene)'),
                ('city','City / town','Ciudad / pueblo'),('state','State / province','Estado / provincia'),
                ('zip','ZIP / postal code','Código postal'),('country','Country','País')]
        if dates:
            labels += [('from','From (MM/DD/YYYY)','Desde (MM/DD/AAAA)'),('to','To (MM/DD/YYYY, or Present)','Hasta (MM/DD/AAAA, o actualidad)')]
        for index,(key,en,es) in enumerate(labels):
            add(prefix+'_'+key,en,es,(page,leaves[index]) if leaves and leaves[index] else None,
                when=when,block=block,optional=key=='unit',format='address_'+key)

    group('identity','Your identity','Su identidad')
    names('name',1,['Pt1Line1_FamilyName[0]','Pt1Line1_GivenName[0]','Pt1Line1_MiddleName[0]'])
    add('dob','Date of birth (MM/DD/YYYY)','Fecha de nacimiento (MM/DD/AAAA)',(1,'Pt1Line3_DOB[0]'),format='date')
    add('alien','A-number, without the letter A (if any)','Número de extranjero, sin la letra A (si tiene)',format='alien',optional=True)
    yesno('other_names','Have you ever used another name?','¿Ha usado otros nombres?')
    for row in range(2):
        stem='Pt1Line2' if row==0 else 'Pt1Line2a'
        names(f'alias{row}',1,[f'{stem}_{n}[0]' for n in ('FamilyName','GivenName','MiddleName')],when={'other_names':'Yes'},block=f'Other name {row+1} / Otro nombre {row+1}')
        if row:
            for question in questions[-3:]:
                question['optional']=True
    yesno('other_dob','Have you ever used another date of birth?','¿Ha usado otra fecha de nacimiento?',1,'Pt1Line3_YN')
    for letter in 'AB':
        add('other_dob_'+letter,'Other date of birth (MM/DD/YYYY)','Otra fecha de nacimiento (MM/DD/AAAA)',(1,f'Pt1Line3{letter}_OtherDOB[0]'),when={'other_dob':'Yes'},format='date',optional=True)
    group('birth','Birth and citizenship','Nacimiento y ciudadanía',2)
    add('sex','Sex','Sexo',kind='select',choices=button_choices(2,'Pt1Line6_CB_Sex',{'/F':('Female','Femenino'),'/M':('Male','Masculino')}))
    for key,leaf,en,es in [('birth_city','Pt1Line7_CityTownOfBirth[0]','City / town of birth','Ciudad / pueblo de nacimiento'),
            ('birth_country','Pt1Line7_CountryOfBirth[0]','Country of birth','País de nacimiento'),
            ('citizenship','Pt1Line8_CountryofCitizenshipNationality[0]','Country of citizenship','País de ciudadanía'),
            ('uscis_account','Pt1Line9_USCISAccountNumber[0]','USCIS online account number (if any)','Número de cuenta en línea de USCIS (si tiene)')]:
        add(key,en,es,(2,leaf),optional=key=='uscis_account')
    yesno('other_alien','Have you ever had another A-number?','¿Ha tenido otro número de extranjero?',2,'Pt1Line5_YN')
    for letter in 'AB':
        add('other_alien_'+letter,'Other A-number (if any)','Otro número de extranjero (si tiene)',(2,f'Pt1Line5{letter}_ANumber[0]'),when={'other_alien':'Yes'},format='alien',optional=True)
    group('arrival','Your most recent U.S. arrival','Su última entrada a Estados Unidos',2)
    for key,leaf,en,es,fmt in [('passport','Pt1Line10_PassportNum[0]','Passport / travel document number used at arrival (if any)','Número de pasaporte / documento de viaje usado al entrar (si tiene)','text'),
        ('passport_expiry','Pt1Line10_ExpDate[0]','Passport expiration date','Fecha de vencimiento del pasaporte','date'),
        ('passport_country','Pt1Line10_Passport[0]','Country that issued the passport','País que emitió el pasaporte','text'),
        ('visa_number','Pt1Line10_VisaNum[0]','Visa number used at arrival (if any)','Número de visa usado al entrar (si tiene)','text'),
        ('visa_issued','Pt1Line10_NonImmDate[0]','Visa issue date (if any)','Fecha de emisión de la visa (si tiene)','date'),
        ('arrival_city','Pt1Line10_CityTown[0]','Arrival city / port of entry','Ciudad / puerto de entrada','text'),
        ('arrival_state','Pt1Line10_State[0]','State of entry','Estado de entrada','state'),
        ('arrival_date','Pt1Line10_DateofArrival[0]','Arrival date (MM/DD/YYYY)','Fecha de entrada (MM/DD/AAAA)','date')]:
        add(key,en,es,(2,leaf),format=fmt,optional=key.startswith(('passport','visa')))
    labels={'/11A':('Admitted after inspection','Admitido después de inspección (Ej.: Visa)'),'/11B':('Paroled after inspection','Recibí parole después de inspección'),
            '/11C':('Entered without admission or parole','Entré sin admisión ni parole'),'/11D':('Other / unsure','Otro / no estoy seguro')}
    entry=add('entry_type','How were you processed when you arrived?','¿Cómo fue procesado al entrar?',kind='select',choices=button_choices(2,'Pt2Line11_CB',labels))
    # Keep the stored answer stable so existing selections and branches still match.
    next(choice for choice in entry['choices'] if choice['state']=='/11A')['en']='Admitted after inspection (e.g., Visa)'
    add('entry_details','Describe your entry and release documents (e.g., I-220A, bond, etc.). Do not guess your legal status.','Describa su entrada y los documentos de liberación (Ej.: I-220A, fianza, etc.). No adivine su estatus legal.',kind='textarea',when={'entry_type':['Other / unsure','Entered without admission or parole']},supplement=(2,1,11))
    add('admission_status','Admission classification as shown on your I-94 (e.g., CHP, DT, B2)','Clasificación de admisión como aparece en su documento I-94 (Ej.: CHP, DT, B2)',(2,'Pt1Line11_Admitted[0]'),when={'entry_type':'Admitted after inspection'},optional=True)
    add('parole_status','Parole classification as shown on your parole document or I-94 (e.g., 212d5, CHP, DT, etc.)','Clasificación de parole como aparece en su documento de Parole o I-94 (Ej.: 212d5, CHP, DT, etc.)',(2,'Pt1Line11_Paroled[0]'),when={'entry_type':'Paroled after inspection'},optional=True)
    group('immigration','Immigration documents and history','Documentos e historial migratorio',3)
    yesno('has_i94','Were you issued an I-94?','¿Le emitieron un I-94?')
    for key,leaf,en,es in [('i94_last','P1Line12_FamilyName[0]','Last name(s) on I-94','Apellidos en el I-94'),('i94_first','P1Line13_GivenName[0]','First name on I-94','Primer nombre en el I-94'),
            ('i94_number','P1Line12_I94[0]','I-94 number','Número de I-94'),('i94_expires','Pt1Line12_Date[0]','Authorized stay expiration (or D/S)','Vencimiento de estadía autorizada (o D/S)'),
            ('i94_status','Pt1Line12_Status[0]','Class of admission on I-94','Clase de admisión en el I-94')]:
        add(key,en,es,(3,leaf),when={'has_i94':'Yes'})
    yesno('first_arrival','Was this your first time in the United States?','¿Fue esta su primera vez en Estados Unidos?',3,'Pt1Line13_YN')
    add('prior_entries','List earlier entries and departures, including dates, locations and status.','Indique entradas y salidas anteriores, con fechas, lugares y estatus.',kind='textarea',when={'first_arrival':'No'},supplement=(3,1,13))
    add('current_status','Current immigration status, if known (e.g., I-220A, bond, parole, etc.)','Estatus migratorio actual si lo conoce (Ej.: I-220A, fianza, parole, etc.)',(3,'Pt1Line14_Status[0]'),optional=True)
    add('current_status_expiry','Current status expiration (if applicable, or N/A)','Vencimiento del estatus actual (si aplica, o N/A)',(3,'Pt1Line15_Date[0]'),optional=True)
    yesno('crew_visa','Have you ever been issued a crewman visa?','¿Le han emitido una visa de tripulante?',3,'Pt1Line16_YN')
    yesno('crew_arrival','Did you last arrive as a vessel or aircraft crew member?','¿Entró por última vez como tripulante de barco o avión?',3,'Pt1Line17_YN')
    group('current_address','Your current U.S. address','Su dirección actual en Estados Unidos',3)
    add('care_of','In care of (if any)','A nombre de (si aplica)',(3,'Part1_Item18_InCareOfName[0]'),optional=True)
    address('current',3,['Pt1Line18_StreetNumberName[0]','Pt1Line18US_AptSteFlrNumber[0]','Pt1Line18_CityOrTown[0]','Pt1Line18_State[0]','Pt1Line18_ZipCode[0]',None])
    add('current_since','Date you started living here (MM/DD/YYYY)','Fecha desde que vive aquí (MM/DD/AAAA)',(3,'Pt1Line18_Date[0]'),format='date')
    yesno('mail_same','Do you receive mail at this address?','¿Recibe su correo en esta dirección?',3,'Pt1Line18_YN')
    group('mailing','Your mailing address','Su dirección postal',3,{'mail_same':'No'})
    add('mail_care','In care of (if any)','A nombre de (si aplica)',(3,'Pt1Line18_CurrentInCareOfName[0]'),optional=True)
    address('mail',3,['Pt1Line18_CurrentStreetNumberName[0]','Pt1Line18_CurrentAptSteFlrNumber[0]','Pt1Line18_CurrentCityOrTown[0]','Pt1Line18_CurrentState[0]','Pt1Line18_CurrentZipCode[0]',None])
    group('history_count','Address history','Historial de direcciones',4)
    add('address_total_count','How many addresses have you lived at in the past five years? (e.g., 3)','¿En cuántas direcciones ha vivido durante los últimos cinco años? (Ej: 3)',kind='number',minimum=1,maximum=MAX_ROWS+1)
    yesno('has_foreign_address','Have you lived outside the United States for more than one year?','¿Ha vivido fuera de Estados Unidos durante más de un año?',hidden=True,default='No')
    group('addresses','Your other addresses in the past five years','Sus otras direcciones durante los últimos cinco años',4)
    prior=['Pt1Line18_PriorStreetName[0]','Pt1Line18_PriorAddress_Number[0]','Pt1Line18_PriorCity[0]','Pt1Line18_PriorProvince[0]','Pt1Line18_PriorPostalCode[0]','Pt1Line18_PriorCountry[0]','Pt1Line18_PriorDateFrom[0]','Pt1Line18PriorDateTo[0]']
    for row in range(1,MAX_ROWS+1):
        address(f'address{row}',4,prior if row==1 else None,when={'address_count':{'at_least':row}},block=f'Address {row} / Dirección {row}',dates=True)
    group('last_foreign','What was your most recent address outside the United States?','¿Cuál fue su dirección más reciente fuera de Estados Unidos?',4)
    address('foreign',4,['Pt1Line18_RecentStreetName[0]','Pt1Line18_RecentNumber[0]','Pt1Line18_RecentCity[0]','Pt1Line18_RecentProvince[0]','Pt1Line18_RecentPostalCode[0]','Pt1Line18_RecentCountry[0]','Pt1Line18_RecentDateFrom[0]','Pt1Line18_RecentDateTo[0]'],dates=True)
    group('social_security','Social Security','Seguro Social',4)
    yesno('has_ssn','Has Social Security ever issued you a card?','¿El Seguro Social le ha emitido una tarjeta?',4,'Pt1Line19_YN')
    add('ssn','Social Security number (9 digits)','Número de Seguro Social (9 dígitos)',(4,'Pt1Line19_SSN[0]'),when={'has_ssn':'Yes'},format='ssn')
    yesno('request_ssn','Would you like SSA to issue a Social Security card?','¿Desea que SSA le emita una tarjeta de Seguro Social?',4,'Pt1Line19_SSA_YN')
    yesno('ssa_consent','Do you authorize USCIS to share information with SSA for that card?','¿Autoriza a USCIS a compartir información con SSA para esa tarjeta?',4,'Pt1Line19_Consent_YN',when={'request_ssn':'Yes'})
    group('caa','Cuban Adjustment Act application','Solicitud bajo la Ley de Ajuste Cubano',5)
    add('caa_basis','CAA applicant category (agency review)','Categoría del solicitante CAA (revisión de la oficina)',kind='select',staff=True,choices=[dict(value=v,en=v,es=e) for v,e in [('Cuban native or citizen','Nacido en Cuba o ciudadano cubano'),('Spouse of qualifying Cuban applicant','Cónyuge de solicitante cubano'),('Child of qualifying Cuban applicant','Hijo de solicitante cubano')]])
    derivative={'caa_basis':['Spouse of qualifying Cuban applicant','Child of qualifying Cuban applicant']}
    names('principal',5,[f'Pt2Line2_{n}[0]' for n in ('FamilyName','GivenName','MiddleName')],when=derivative,block='Principal applicant / Solicitante principal')
    add('principal_dob','Principal applicant date of birth','Fecha de nacimiento del solicitante principal',(5,'Pt1Line2_DOB[0]'),when=derivative,format='date')
    add('principal_alien','Principal applicant A-number (if any)','Número de extranjero del solicitante principal (si tiene)',(5,'Pt2Line2_AlienNumber[0]'),when=derivative,format='alien',optional=True)
    yesno('eoir_adjustment','Are you applying for adjustment with the immigration court?','¿Está solicitando la residencia ante la corte de inmigración?',5,'Pt2Line1_YN')
    yesno('visa_residence','Have you previously applied for an immigrant visa at a U.S. consulate?','¿Ha solicitado antes una visa de inmigrante en un consulado de Estados Unidos?',8,'Pt4Line1_YN')
    for key,leaf,en,es in [('consulate_city','Pt4Line2_CityTown[0]','Consulate city','Ciudad del consulado'),('consulate_country','Pt4Line2_CityTownOfBirth[0]','Consulate country','País del consulado'),('visa_decision','Pt4Line3_Decision[0]','Decision','Decisión'),('visa_decision_date','Pt4Line4_Date[0]','Decision date','Fecha de la decisión')]:
        add(key,en,es,(8,leaf),when={'visa_residence':'Yes'})
    yesno('prior_lpr','Have you previously been a U.S. permanent resident?','¿Ha sido residente permanente de Estados Unidos?',8,'Pt4Line5_YN')
    yesno('rescinded','Was your permanent resident status ever rescinded?','¿Le han revocado su residencia permanente?',8,'Pt4Line6_YN')
    group('employment_count','Employment history','Historial de empleo',8)
    add('work_count','How many jobs have you had in total in the past five years?','¿Cuántos empleos ha tenido en total en los últimos cinco años?',kind='number',minimum=1,maximum=MAX_ROWS)
    yesno('has_foreign_work','Before coming to the United States, did you work? (Including self-employment)','¿Antes de venir a Estados Unidos, usted trabajaba? (Incluyendo cuentapropias)')
    group('employment','Your jobs in the past five years','Sus empleos durante los últimos cinco años',8)
    for row in range(1,MAX_ROWS+1):
        condition={'work_count':{'at_least':row}}
        block=f'Job #{row} / Trabajo #{row}'
        add(f'work{row}_employer','Company name (if you work for yourself, enter self-employed)','Nombre de la compañía (si trabaja para usted, ponga cuentapropia)',(8,'Pt4Line7_EmployerName[2]') if row==1 else None,when=condition,block=block)
        add(f'work{row}_occupation','Occupation','Ocupación',(8,'Pt4Line7_EmployerName[1]') if row==1 else None,when=condition,block=block)
        leaves=['Part4Line7_StreetName[0]','P4Line7_Number[0]','P4Line7_City[0]','P4Line7_Province[0]','P4Line7_PostalCode[0]','P4Line7_Country[0]','Pt4Line7_DateFrom[0]','Pt4Line7_DateTo[0]'] if row==1 else None
        address(f'work{row}',9,leaves,when=condition,block=block,dates=True)
        add(f'work{row}_support','Financial support source (if unemployed / retired)','Fuente de apoyo económico (si no trabaja / está jubilado)',(9,'Part4Line7_StreetName[1]') if row==1 else None,when=condition,block=block,optional=True,staff=True)
    group('foreign_work','Most recent job outside the United States','Último empleo fuera de Estados Unidos',9,{'has_foreign_work':'Yes'})
    add('foreign_employer','Company name (if you work for yourself, enter self-employed)','Nombre de la compañía (si trabaja para usted, ponga cuentapropia)',(9,'Pt4Line8_EmployerName[0]'))
    add('foreign_occupation','Occupation','Ocupación',(9,'Pt4Line8_Occupation[0]'))
    address('foreign_work',9,['P4Line8_StreetName[0]','P4Line8_Number[0]','P4Line8_City[0]','P4Line8_Province[0]','P4Line8_PostalCode[0]','P4Line8_Country[0]','Pt4Line8_DateFrom[0]','Pt4Line8_DateTo[0]'],dates=True)
    group('parents','Your parents','Sus padres',9)
    for n,page,prefix,birth in [(1,9,'Pt5Line1','Pt5Line3_DateofBirth[0]'),(2,10,'Pt5Line6','Pt5Line8_DateofBirth[0]')]:
        parent_en,parent_es=('Your mother','Su madre') if n==1 else ('Your father','Su padre')
        block=f'{parent_en} / {parent_es}'
        names(f'parent{n}',page,[f'{prefix}_{c}[0]' for c in ('FamilyName','GivenName','MiddleName')],block=block)
        add(f'parent{n}_dob','Date of birth, if known (MM/DD/YYYY)','Fecha de nacimiento, si la conoce (MM/DD/AAAA)',(page,birth),block=block,format='date',optional=True)
        add(f'parent{n}_country','Country of birth','País de nacimiento',(10,'Pt5Line5_CityTownOfBirth[0]' if n==1 else 'Pt5Line10_CityTownOfBirth[0]'),block=block)
        names(f'parent{n}_birth',page,[f'Pt5Line{2 if n==1 else 7}_{c}[0]' for c in ('FamilyName','GivenName','MiddleName')],block=f'{parent_en} - Other birth name if different from the current name / {parent_es} - Otro nombre de nacimiento si es diferente del actual.')
        for question in questions[-3:]:
            question['optional']=True
    group('marital','Your marital history','Su historial matrimonial',10)
    labels={'/1':('Single, never married','Soltero, nunca casado'),'/2':('Married','Casado'),'/3':('Divorced','Divorciado'),'/4':('Widowed','Viudo'),'/5':('Marriage annulled','Matrimonio anulado'),'/7':('Legally separated','Separado legalmente')}
    add('marital_status','Current marital status','Estado civil actual',kind='select',choices=button_choices(10,'Pt6Line1_MaritalStatus',labels))
    add('marriages','How many times in total have you been legally married?','¿Cuántas veces en total usted se ha casado legalmente?',(10,'Pt6Line3_TimesMarried[0]'),kind='number',minimum=0,maximum=999)
    add('spouse_military','Is your spouse currently a member of the U.S. armed forces or Coast Guard?','¿Su cónyuge pertenece actualmente a las Fuerzas Armadas o la Guardia Costera de Estados Unidos?',kind='select',
        choices=button_choices(10,'Pt5Line2_YNNA',{'/Y':('Yes','Sí'),'/N':('No','No'),'/A':('Not applicable','No aplica')}),when={'marital_status':['Married','Legally separated']})
    group('spouse','Your current spouse','Su cónyuge actual',10,{'marital_status':['Married','Legally separated']})
    names('spouse',10,[f'Pt6Line4_{c}[0]' for c in ('FamilyName','GivenName','MiddleName')])
    add('spouse_alien','Spouse A-number (if any)','Número de extranjero del cónyuge (si tiene)',(10,'Pt6Line5_AlienNumber[0]'),format='alien',optional=True)
    add('spouse_dob','Spouse date of birth (MM/DD/YYYY)','Fecha de nacimiento del cónyuge (MM/DD/AAAA)',(10,'Pt5Line8_DateofBirth[1]'),format='date')
    add('spouse_birth_country','Spouse country of birth','País de nacimiento del cónyuge',(10,'Pt6Line7_Country[0]'))
    address('spouse',10,['Part6Line8_StreetName[0]','P6Line8_Number[0]','P6Line8_City[0]','P6Line8_Province[0]','P6Line8_PostalCode[0]','P6Line8_Country[0]'])
    for key,leaf,en,es in [('marriage_city','Pt6Line10_CityTownOfBirth[0]','Marriage city','Ciudad del matrimonio'),('marriage_state','Pt6Line10_State[0]','Marriage state / province','Estado / provincia del matrimonio'),('marriage_country','Pt6Line10_Country[0]','Marriage country','País del matrimonio'),('marriage_date','Pt5Line8_DateofBirth[2]','Marriage date (MM/DD/YYYY)','Fecha del matrimonio (MM/DD/AAAA)')]:
        add(key,en,es,(11,leaf))
    yesno('spouse_apply','Is your spouse also applying for an I-485?','¿Su cónyuge también solicita un I-485?',11,'Pt6Line11_YN')
    group('prior_marriages','Previous marriage','Matrimonio anterior',11)
    yesno('married_more_than_once','Have you been married more than once?','¿Se ha casado más de una vez?')
    condition={'married_more_than_once':'Yes'}
    block='Immediately previous marriage / Matrimonio inmediatamente anterior'
    names('ex1',11,[f'Pt6Line12_{c}[0]' for c in ('FamilyName','GivenName','MiddleName')],when=condition,block=block)
    for key,leaf,en,es in [('dob','Pt5Line8_DateofBirth[3]','Former spouse date of birth','Fecha de nacimiento del excónyuge'),('birth_country','Pt6Line14_Country[0]','Country of birth','País de nacimiento'),('citizenship','Pt6Line15_Country[0]','Country of citizenship','País de ciudadanía'),('date','Pt6Line16_DateofBirth[0]','Marriage date','Fecha del matrimonio'),('city','Pt6Line10_CityTownOfBirth[1]','Marriage city','Ciudad del matrimonio'),('state','Pt6Line10_State[1]','Marriage state / province','Estado / provincia del matrimonio'),('country','Pt6Line10_Country[1]','Marriage country','País del matrimonio'),('end_city','Pt6Line18_CityTownOfBirth[0]','City where marriage ended','Ciudad donde terminó el matrimonio'),('end_state','Pt6Line18_State[0]','State / province where marriage ended','Estado / provincia donde terminó'),('end_country','Pt6Line18_Country[0]','Country where marriage ended','País donde terminó'),('end_date','Pt6Line16_DateofBirth[1]','Date marriage ended','Fecha en que terminó')]:
        add(f'ex1_{key}',en,es,(11,leaf),when=condition,block=block)
    labels={'/1':('Annulled','Anulado'),'/2':('Divorced','Divorciado'),'/3':('Spouse deceased','Cónyuge fallecido'),'/4':('Other','Otro')}
    choices=button_choices(11,'Pt6Line19_MaritalStatus',labels)
    add('ex1_ended','How did the marriage end?','¿Cómo terminó el matrimonio?',kind='select',choices=choices,when=condition,block=block)
    group('children_count','Your children','Sus hijos',12)
    add('children_count','How many living children do you have, including adopted children and stepchildren of any age?','¿Cuántos hijos vivos tiene, incluidos hijos adoptivos e hijastros de cualquier edad?',(12,'Pt6Line1_TotalChildren[0]'),kind='number',minimum=0,maximum=MAX_ROWS)
    group('children','Your children’s details','Datos de sus hijos',12)
    for row in range(1,MAX_ROWS+1):
        condition={'children_count':{'at_least':row}}
        block=f'Child {row} / Hijo {row}'
        stem='Pt7Line'+str(row+1)
        names(f'child{row}',12,[f'{stem}_{c}[0]' if row<=2 else None for c in ('FamilyName','GivenName','MiddleName')],when=condition,block=block)
        for key,suffix,en,es in [('alien','AlienNumber','A-number (if any)','Número de extranjero (si tiene)'),('dob','DateofBirth','Date of birth','Fecha de nacimiento'),('country','Country','Country of birth','País de nacimiento'),('relationship','Relationship','Relationship (biological, adopted, stepchild)','Parentesco (biológico, adoptivo, hijastro)')]:
            add(f'child{row}_{key}',en,es,(12,f'{stem}_{suffix}[0]') if row<=2 else None,when=condition,block=block,optional=key=='alien')
        yesno(f'child{row}_apply','Is this child/stepchild applying for an I-485?','¿Este hijo/hijastro solicita un I-485?',12 if row<=2 else None,stem+'_YN' if row<=2 else None,when=condition,block=block)
    group('biographic','Biographic information about you','Información biográfica sobre usted',13)
    add('ethnicity','Ethnicity','Etnicidad',kind='select',choices=button_choices(13,'Pt7Line1_Ethnicity',{'/H':('Hispanic or Latino','Hispano o latino'),'/N':('Not Hispanic or Latino','No hispano ni latino')}))
    add('race','Race','Raza',kind='select',choices=button_choices(13,'Pt7Line2_Race',{
        '/WH':('White','Blanco'),'/BL':('Black or African American','Negro o afroamericano'),
        '/AS':('Asian','Asiático'),'/AI':('American Indian or Alaska Native','Indígena americano o nativo de Alaska'),
        '/HW':('Native Hawaiian or Other Pacific Islander','Nativo de Hawái u otra isla del Pacífico')}))
    add('height_ft','Height: feet','Estatura: pies',(13,'Pt7Line3_HeightFeet[0]'),kind='number',minimum=0,maximum=8)
    add('height_in','Height: inches','Estatura: pulgadas',(13,'Pt7Line3_HeightInches[0]'),kind='number',minimum=0,maximum=11)
    add('weight','Weight in pounds','Peso en libras',kind='number',minimum=1,maximum=999)
    for key,stem,labels in [('eyes','Pt7Line5_Eyecolor',{'/BU':('Blue','Azul'),'/BL':('Black','Negro'),'/BN':('Brown','Pardos'),'/GR':('Gray','Gris'),'/GN':('Green','Verde'),'/HA':('Hazel','Avellana'),'/MA':('Maroon','Castaño rojizo'),'/PN':('Pink','Rosado'),'/UN':('Unknown / Other','Desconocido / Otro')}),('hair','Pt7Line6_Haircolor',{'/NH':('Bald','Calvo'),'/BL':('Black','Negro'),'/BN':('Blond','Rubio'),'/BR':('Brown','Castaño'),'/GR':('Gray','Gris'),'/RD':('Red','Rojo'),'/SA':('Sandy','Rubio oscuro'),'/WH':('White','Blanco'),'/OT':('Unknown / Other','Desconocido / Otro')})]:
        add(key,'Eye color' if key=='eyes' else 'Hair color','Color de ojos' if key=='eyes' else 'Color de cabello',kind='select',choices=button_choices(13,stem,labels))
    group('organizations','Organizations and memberships','Organizaciones y membresías',13)
    yesno('organizations','Have you belonged to or been involved with any organization, association, fund, foundation, party, club or similar group anywhere? (including military service)','¿Ha pertenecido o estado vinculado a alguna organización, asociación, fondo, fundación, partido, club o grupo similar en algún país? (incluyendo servicio militar)',13,'Pt8Line1_YesNo')
    add('organization_count','How many organizations?','¿Cuántas organizaciones?',kind='number',minimum=1,maximum=MAX_ROWS,when={'organizations':'Yes'})
    for row in range(1,MAX_ROWS+1):
        condition={'organizations':'Yes','organization_count':{'at_least':row}}
        leaves=(['Pt9Line2_Organization1[0]','Pt9Line3_CityTownOfBirth[0]','Pt9Line3_State[0]','Pt9Line3_Country[0]','Pt9Line4_FamilyName[0]','Pt9Line4_Involvement[0]','Pt9Line5_DateFrom[0]','Pt9Line5_DateTo[0]'] if row==1 else
                ['Pt9Line6_Organization2[0]','Pt9Line7_CityTownOfBirth[0]','Pt9Line7_State[0]','Pt9Line7_Country[0]','Pt9Line8_FamilyName[0]','Pt9Line8_Involvement[0]','Pt9Line9_DateFrom[0]','Pt9Line9_DateTo[0]'] if row==2 else [None]*8)
        for (key,en,es),leaf in zip([('name','Organization name','Nombre de la organización'),('city','City','Ciudad'),('state','State / province','Estado / provincia'),('country','Country','País'),('purpose','Purpose and activities','Propósito y actividades'),('role','Your involvement / role','Su participación / cargo'),('from','From','Desde'),('to','To, or Present','Hasta, o actualidad')],leaves):
            add(f'org{row}_{key}',en,es,(13 if row==1 or key=='name' else 14,leaf) if leaf else None,when=condition,block=f'Organization {row} / Organización {row}')
    group('screening','Immigration and legal history','Historial migratorio y legal',14)
    screenings=[('visa_denied','Have you ever been denied a U.S. visa?','¿Le han negado alguna vez una visa de Estados Unidos?','Pt9Line11_YesNo',11),
        ('court','Are you now, or have you ever been, in immigration court or removal proceedings, including expedited removal?','¿Está o ha estado alguna vez en corte de inmigración o en un proceso de deportación, incluida la deportación expedita?','Pt8Line18_YesNo',14),
        ('relief','Have you applied for protection or relief from removal, such as asylum?','¿Ha solicitado protección o algún alivio de deportación, como asilo?','Pt8Line23_YesNo',18),
        ('detained','Have you ever been arrested, cited, charged or detained anywhere? (This includes immigration detention when entering the United States or detention in your country related to what you stated in your asylum application.)','¿Ha sido arrestado, citado, acusado o detenido en algún lugar? (Esto incluye al entrar a Estados Unidos por inmigración o en su país por motivos relacionados con lo que puso en su solicitud de asilo).','Pt8Line22_YesNo',22)]
    for key,en,es,stem,item in screenings:
        yesno(key,en,es,14,stem)
        detail_en='State the date you submitted your asylum application and the case number.' if key=='relief' else 'Explain what happened, dates, places, reasons and outcome.'
        detail_es='Mencione la fecha en que sometió el asilo y el número de caso.' if key=='relief' else 'Explique lo ocurrido, fechas, lugares, motivos y resultado.'
        add(key+'_details',detail_en,detail_es,kind='textarea',when={key:'Yes'},supplement=(14,9,item),note_title=en)
    yesno('crime','Have you ever committed a crime anywhere, even without an arrest or conviction?','¿Ha cometido algún delito en cualquier país, aunque no haya sido arrestado ni condenado?',15,'Pt9Line23_YesNo')
    add('crime_details','Describe each incident, date, location, charges, outcome, sentence or detention.','Describa cada incidente, fecha, lugar, cargos, resultado, sentencia o detención.',kind='textarea',when={'crime':'Yes'},supplement=(15,9,23),note_title='Criminal history')
    group('contact','Contact information','Información de contacto',22)
    add('phone','Daytime U.S. phone number','Teléfono de Estados Unidos',(22,'Pt3Line3_DaytimePhoneNumber1[0]'),format='phone')
    add('mobile','Mobile phone (if different)','Teléfono móvil (si es diferente)',(22,'Pt3Line4_MobileNumber1[0]'),format='phone',optional=True)
    add('email','Email','Correo electrónico',(22,'Pt3Line5_Email[0]'),format='email')
    unit_maps={'current':(3,'Pt1Line18US_Unit'),'mail':(3,'Pt1Line18_CurrentUnit'),'address1':(4,'Pt1Line18_PriorAddress_Unit'),
               'foreign':(4,'Pt1Line18_RecentUnit'),'work1':(9,'P4Line7_Unit'),'foreign_work':(9,'P4Line8_Unit'),'spouse':(10,'P6Line8_Unit')}
    for prefix,(page,stem) in unit_maps.items():
        unit=next(q for q in questions if q['key']==prefix+'_unit')
        selected_group=next(g for g in groups if g['key']==unit['group'])
        current=selected_group
        choices=[]
        for f in catalogue()['fields']:
            if f['page']==page and f['leaf'].startswith(stem+'['):
                state=next(s for s in f['states'] if s!='/Off')
                en,es={'APT':('Apartment','Apartamento'),'STE':('Suite','Suite'),'FLR':('Floor','Piso')}[state.strip('/ ')]
                choices.append(dict(value=en,en=en,es=es,field=f['name'],state=state))
        add(prefix+'_unit_type','Unit type (if any)','Tipo de unidad (si tiene)',kind='select',choices=choices,when=unit['when'],block=unit.get('block'),optional=True,staff=prefix in ('address1','work1','foreign_work'))
        inserted=questions.pop()
        questions.insert(questions.index(unit),inserted)
        selected_group['fields'].remove(inserted['key'])
        selected_group['fields'].insert(selected_group['fields'].index(unit['key']),inserted['key'])
    if len({q['key'] for q in questions}) != len(questions):
        raise ValueError('Managed I-485 question keys must be unique.')
    translation_keys={'entry_details','prior_entries','visa_denied_details','court_details','relief_details',
                      'detained_details','crime_details','foreign_occupation'}
    translation_keys.update(f'work{row}_occupation' for row in range(1,MAX_ROWS+1))
    translation_keys.update(f'org{row}_{key}' for row in range(1,MAX_ROWS+1) for key in ('purpose','role'))
    for question in questions:
        question['form_code']=CODE
        question['translate_to_english']=question['key'] in translation_keys
    return dict(groups=groups,questions=questions)

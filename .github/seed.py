import json, sys, datetime, urllib.request, uuid, http.cookiejar
B='http://127.0.0.1:8484'
jar=http.cookiejar.CookieJar(); op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
def call(m,p,b=None,raw=None,ct='application/json'):
    d=raw if raw is not None else (json.dumps(b).encode() if b is not None else None)
    r=urllib.request.Request(B+p,data=d,method=m,headers={'Content-Type':ct})
    try: t=op.open(r).read()
    except urllib.error.HTTPError as e: print(m,p,e.code,e.read()[:300]); raise
    return json.loads(t) if t else None
call('POST','/api/auth/setup',dict(username='sam',password='kitchen-table-9',display_name='Sam',setup_code='ABCD-1234'))
R=[(9,'Smoky Beef Burger','burger',15,20,4,['600 g beef mince','4 brioche buns','1 onion, sliced','1 tsp smoked paprika','1/2 cucumber, sliced','2 cups shredded cabbage','1 tsp salt'],['Shape the mince into 4 patties and season them with the paprika and salt.','Fry on high heat for 8 minutes, turning once.','Toast the buns, then stack with cucumber, cabbage and onion.']),
(2,'Chickpea and Potato Curry','stew',10,20,4,['2 cups chickpeas','500 g potatoes, cubed','1 onion, chopped','3 cloves garlic, crushed','2 tbsp curry powder','400 ml coconut milk','1 cup fresh coriander'],['Fry the onion and garlic for 5 minutes, then stir in the curry powder.','Add the potatoes, chickpeas and coconut milk and simmer for 15 minutes.','Top with coriander and serve with rice.']),
(3,'Halloumi Burger with Fries','burger',10,20,2,['250 g halloumi, sliced','2 sesame buns','1 avocado','2 lettuce leaves','400 g potatoes, cut into fries','2 tbsp olive oil'],['Bake the fries for 20 minutes.','Fry the halloumi for 4 minutes until golden.','Stack with avocado and lettuce in toasted buns.']),
(4,'Silky Rice Noodles','pasta',5,15,2,['200 g rice noodles','1 l vegetable stock','2 cloves garlic, sliced','1 tbsp soy sauce','2 spring onions'],['Simmer the stock with the garlic for 10 minutes.','Cook the noodles in it for 4 minutes.','Finish with soy sauce and spring onions.']),
(5,'Korean Bibimbap','rice',15,15,2,['2 cups cooked rice','2 eggs','1 carrot, in thin strips','1 cup bean sprouts','2 sheets nori','1 tbsp sesame oil','1 tbsp chilli paste'],['Fry the carrot and sprouts in the sesame oil for 3 minutes.','Crisp the rice in a hot stone bowl for 8 minutes.','Top with the vegetables, nori, egg and chilli paste.']),
(6,'Avocado Toast with Soft Eggs','egg',3,7,1,['2 slices bread','2 eggs','1/2 avocado','1 cup baby spinach','Black pepper'],['Boil the eggs for 6 minutes and cool them.','Toast the bread and top with spinach, avocado and the halved eggs.']),
(7,'Chocolate Brownies with Mint','dessert',15,30,9,['200 g dark chocolate','150 g butter','3 eggs','1 cup sugar','3/4 cup all-purpose flour','Fresh mint'],['Heat the oven to 350°F and melt the chocolate with the butter.','Whisk in the eggs, sugar and flour.','Bake for 30 minutes, cool and top with mint.']),
(8,'Hash Browns with Poached Eggs','egg',10,20,2,['500 g potatoes, grated','2 eggs','100 g halloumi','2 tomatoes, halved','2 tbsp pumpkin seeds','1 tbsp olive oil'],['Squeeze the potatoes dry, shape and fry for 12 minutes.','Grill the tomatoes and halloumi.','Poach the eggs for 3 minutes and put everything together.'])]
def img(i,n):
    b=uuid.uuid4().hex; f=open(f''+__import__("os").environ["GITHUB_WORKSPACE"]+f'/app/test/pictures/{n}.jpg','rb').read()
    call('POST',f'/api/recipes/{i}/image',raw=(f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.jpg"\r\nContent-Type: image/jpeg\r\n\r\n').encode()+f+f'\r\n--{b}--\r\n'.encode(),ct=f'multipart/form-data; boundary={b}')
ids={}
for n,t,c,p,k,s,ing,st in R:
    r=call('POST','/api/recipes',dict(title=t,prep_minutes=p,cook_minutes=k or None,servings=s,ingredients=[dict(text=x) for x in ing],steps=[dict(text=x) for x in st],source_url='https://example.com/recipe' if n in(2,7) else ''))
    ids[n]=r['id']; img(r['id'],n); call('PUT',f'/api/recipes/{r["id"]}/category',dict(category=c))
g=lambda t,x=None: dict(text=t,group=x)
r=call('POST','/api/recipes',dict(title='Creamy Salmon with Spinach',description='Golden salmon in a garlic cream with spinach, all in one pan.',prep_minutes=15,cook_minutes=20,servings=4,
 ingredients=[g('800 g salmon fillets, in pieces','In the pan'),g('1 tbsp olive oil','In the pan'),g('1 large shallot, sliced','In the pan'),g('3 cloves garlic, sliced','In the pan'),g('1/2 cup cream','In the pan'),g('200 g baby spinach','In the pan'),g('2 tbsp lemon juice','In the pan'),g('2 tbsp melted butter','To finish'),g('1 tsp chilli flakes','To finish')],
 steps=[g('Pat the salmon dry and season it with salt, pepper and a little lemon zest.'),g('Sear the salmon in a hot pan until golden on both sides, then take it out and soften the shallot and garlic for 3 minutes.'),g('Pour in the cream, add the spinach and the salmon and simmer for 10-12 minutes, until the salmon flakes.'),g('Spoon over the butter, sprinkle with chilli flakes and serve straight from the pan.')],notes='Dry the salmon well first, so it turns golden instead of steaming.'))
ids[1]=r['id']; img(r['id'],1); call('PUT',f'/api/recipes/{r["id"]}/category',dict(category='seafood'))
for n in(1,7): call('PUT',f'/api/recipes/{ids[n]}/mark',dict(favourite=True))
call('POST',f'/api/recipes/{ids[1]}/cooked')
for name,ns in(('Sunday lunch',(8,2,5,1)),('Quick dinners',(4,3)),('Something sweet',(7,))):
    f=call('POST','/api/folders',dict(name=name))
    for n in ns: call('POST',f'/api/folders/{f["id"]}/recipes',dict(recipe_id=ids[n]))
L=call('GET','/api/lists')[0]
call('POST',f'/api/lists/{L["id"]}/recipes',dict(recipe_id=ids[1],factor=1)); call('POST',f'/api/lists/{L["id"]}/items',dict(text='2 l milk\nbread\n1 kg potatoes\ndish soap'))
x=call('GET',f'/api/lists/{L["id"]}')
for i in x['items'][:2]: call('PUT',f'/api/lists/{L["id"]}/items/{i["id"]}',dict(checked=True))
t=datetime.date.today(); mon=t-datetime.timedelta(days=t.weekday())
for d,s,n in((0,'Dinner',4),(1,'Dinner',3),(2,'Lunch',6),(2,'Dinner',2),(4,'Dinner',1),(5,'Breakfast',8),(6,'Lunch',5),(6,'Snack',7)):
    call('POST','/api/plan',dict(day=str(mon+datetime.timedelta(days=d)),slot=s,recipe_id=ids[n]))
call('POST','/api/plan',dict(day=str(mon+datetime.timedelta(days=3)),slot='Dinner',note='Eating out'))
print(ids)
today=str(datetime.datetime.utcnow().date())
if not any(e['slot']=='Dinner' for e in call('GET',f'/api/plan?start={today}&days=1')['entries']): call('POST','/api/plan',dict(day=today,slot='Dinner',recipe_id=ids[1]))
who=call('POST','/api/auth/login',dict(username='sam',password='kitchen-table-9')); user=call('GET','/api/auth/status')['user']
from xml.sax.saxutils import escape
open('/tmp/prefs.xml','w').write('<?xml version="1.0" encoding="utf-8" standalone="yes" ?>\n<map><string name="flutter.server">http://10.0.2.2:8484</string><string name="flutter.token">%s</string><string name="flutter.user">%s</string></map>\n'%(who['token'],escape(json.dumps(user))))
open('/tmp/ids.sh','w').write(f'SALMON={ids[1]}\nTOKEN={who["token"]}\nLIST={L["id"]}\n')

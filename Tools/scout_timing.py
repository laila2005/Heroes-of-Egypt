from rec import run
L=['DecorateHara','IftarRush','Pickpocket','LanternWorkshop','FamilyIftar','KhamaseenRescue','AirAmbulance','Graduation']
steps=[]; T=1
for lv in L:
    steps += [{'at':T,'level':lv},{'at':T+4,'follow':'on'}]
    for k in range(1,9):
        steps.append({'at':T+k*10,'screen':f'{lv}_{k*10:03d}'})
    steps.append({'at':T+85,'follow':'off'})
    T += 88
run('time378',steps,T+2,1280,720)

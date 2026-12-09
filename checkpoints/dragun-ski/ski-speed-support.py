import os
from pathlib import Path
denied = os.path.normcase(os.path.join(os.environ['SystemRoot'],'System32','config','systemprofile','AppData','Local','Microsoft','WindowsApps'))
os.environ['PATH'] = os.pathsep.join(p for p in os.environ.get('PATH','').split(os.pathsep) if os.path.normcase(os.path.normpath(p.strip('"'))) != denied)
from pathlib import Path
import json, math
from isaacsim import SimulationApp
app = SimulationApp({"headless": True})
import omni.usd, omni.physx
from pxr import Gf, PhysxSchema, UsdPhysics, PhysicsSchemaTools
import numpy as np
root = Path(__file__).parent
ctx = omni.usd.get_context()
try:
    amplitude=6
    for start_case in (0,1):
        rate=3840
        catch_gain=1
        placement_gain=1
        ankle_offset=-2
        roll_sign=3
        topology="locked"
        handover_sign=1
        polarity=1
        trim=4
        ctx.open_stage(str(root / ('planted-'+topology+'.usdc')))
        app.update()
        stage = ctx.get_stage()
        PhysxSchema.PhysxSceneAPI.Apply(stage.GetPrimAtPath('/PhysicsScene')).CreateTimeStepsPerSecondAttr(rate)
        bodies={}
        for prim in stage.Traverse():
            if prim.HasAPI(UsdPhysics.RigidBodyAPI):
                PhysxSchema.PhysxContactReportAPI.Apply(prim).CreateThresholdAttr(0.)
                velocity=UsdPhysics.RigidBodyAPI(prim).GetVelocityAttr()
                v=velocity.Get()
                velocity.Set(Gf.Vec3f(v[0],v[1]+.001*start_case,v[2]))
                mass=UsdPhysics.MassAPI(prim)
                bodies[str(prim.GetPath())]=(mass.GetMassAttr().Get(),np.asarray(mass.GetCenterOfMassAttr().Get()))
        import omni.timeline
        timeline = omni.timeline.get_timeline_interface()
        timeline.play()
        app.update()
        sim = omni.physx.get_physx_simulation_interface()
        phys = omni.physx.get_physx_interface()
        targets={}
        for name in ('RSwing','RKnee','RAnkle','LSwing','LKnee','LAnkle','LTilt','RTilt'):
            joint=stage.GetPrimAtPath('/Walker/Joints/'+name)
            attr=joint.GetAttribute('drive:angular:physics:targetPosition')
            targets[name]=(attr,attr.Get(),joint.GetAttribute('physics:lowerLimit').Get(),joint.GetAttribute('physics:upperLimit').Get())
        ankle_drives={}
        ankle_factors=[1.,1.]
        for side in "LR":
            drive=stage.GetPrimAtPath('/Walker/Joints/'+side+'Ankle').GetAttribute('drive:angular:physics:stiffness')
            nominal=drive.Get()
            assert nominal and nominal>0
            ankle_drives[side]=(drive,nominal)
        sole=[]
        for c in stage.GetPrimAtPath('/Walker/RAnkle').GetChildren():
            if c.GetName().startswith('Proxy_BladeSegment'):
                from pxr import UsdGeom
                sole.extend(UsdGeom.Mesh(c).GetPointsAttr().Get())
        sole=np.asarray(sole)
        left_sole=np.vstack([np.asarray(UsdGeom.Mesh(c).GetPointsAttr().Get()) for c in stage.GetPrimAtPath('/Walker/LAnkle').GetChildren() if c.GetName().startswith('Proxy_BladeSegment')])
        from omni.physx import get_physx_cooking_interface
        from pxr import UsdUtils
        stage_id=UsdUtils.StageCache.Get().GetId(stage).ToLongInt()
        cooked={}
        for side in ('L', 'R'):
            segments=[]
            for prim in stage.GetPrimAtPath('/Walker/'+side+'Ankle').GetChildren():
                if not prim.GetName().startswith('Proxy_BladeSegment'):
                    continue
                pieces=[]
                def collect(result, convexes):
                    for hull in convexes:
                        pieces.extend((v.x,v.y,v.z) for v in hull.vertices)
                get_physx_cooking_interface().request_convex_collision_representation(
                    stage_id=stage_id, collision_prim_id=PhysicsSchemaTools.sdfPathToInt(str(prim.GetPath())),
                    run_asynchronously=False, on_result=collect)
                if not pieces:
                    raise RuntimeError('No cooked vertices for '+str(prim.GetPath()))
                segments.append(np.asarray(pieces))
            assert len(segments)==12
            cooked[side]=np.vstack(segments)
        catch_start=None
        prep_pitch=None
        reference_pitch=None
        hip_feedback=0.
        left_feedback=0.
        advance_start=None
        lift_offsets={"LSwing":.4984,"LKnee":4.004,"LAnkle":-4.5025}
        catch_offsets={'LSwing':-7.81,'LKnee':-6.97,'LAnkle':14.78}
        frames=[]
        self_window=[]
        ground_violations=[]
        blade_load_samples=[]
        applied_reach={}
        sagittal_targets={}
        cushion_start=None
        fifth_start=None
        fifth_release=None
        sixth_air=False
        previous_right_vx=None
        support_trim=0.
        exchanges=[]
        swing_side=None
        swing_start=None
        cleared=False
        right_air_since=None
        right_retract_deg=0.
        seventh_clear=False
        eighth_start=None
        seventh_start=None
        sixth_start=None
        onset_tilt=None
        plant_start=None
        rescue_start=None
        return_start=None
        return_level=0.0
        third_start=None
        swing_air=False
        brake_start=None
        second_reload=None
        fine=[]
        for i in range(round(1.75*rate)):
            if i%(rate//120)==0:
                u=np.clip((i/rate-.15)/.16,0,1)
                if catch_gain and exchanges:
                    for j,side in enumerate("LR"):
                        drive,nominal=ankle_drives[side]
                        # Low pitch preceded the backward loss. Restore stock stiffness near the reference gait.
                        yield_fraction=float(np.clip((7.5-sample_pitch)/5.0,0.,1.))
                        factor=1.-.4*yield_fraction if blade_loads[j]>.25 else 1.
                        if factor!=ankle_factors[j]:
                            drive.Set(nominal*factor)
                            ankle_factors[j]=factor
                pulse=np.sin(np.pi*u)**2
                ramp=1.0
                release=np.clip((.25-i/rate)/.10,0,1)
                if brake_start is not None:
                    elapsed=i/rate-brake_start
                    release=max(release,brake_level*np.clip(1-max(0,elapsed-.04)/.10,0,1))
                wanted=0.
                if reference_pitch is not None and right_load>.25 and third_start is None:
                    wanted=polarity*np.clip(.65*(sample_pitch-(prep_pitch if prep_pitch is not None else reference_pitch)),0,4)
                hip_feedback+=float(np.clip(wanted-hip_feedback,-.75,.75))
                left_wanted=0.
                if advance_start is not None and left_load>.25:
                    left_wanted=handover_sign*np.clip(.65*(sample_pitch-reference_pitch),0,4)
                left_feedback+=float(np.clip(left_wanted-left_feedback,-.75,.75))
                for side in ('LTilt','RTilt'):
                    attr,n,lo,hi=targets[side]
                    bias = 0.0
                    if side == 'RTilt' and second_reload is not None:
                        support_phase = np.clip((i/rate-second_reload)/.13, 0., 1.)
                        bias = roll_sign * np.sin(np.pi*support_phase)**2
                    attr.Set(float(np.clip(n+amplitude*ramp*release+bias,lo,hi)))
                for name,delta in [('RSwing',-4),('RKnee',10),('RAnkle',-6),('LSwing',2),('LKnee',-5),('LAnkle',3)]:
                    attr,n,lo,hi=targets[name]
                    alpha=0 if catch_start is None else np.clip((i/rate-catch_start)/.065,0,1)
                    lift=1.5*lift_offsets.get(name,0)*alpha*alpha*(3-2*alpha)
                    beta=0 if advance_start is None else np.clip((i/rate-advance_start)/.065,0,1)
                    lower=0 if advance_start is None else np.clip((i/rate-advance_start-.065)/.045,0,1)
                    extra_height=(8/3)*lift_offsets.get(name,0)*(1-lower*lower*(3-2*lower))
                    offset=lift+(catch_offsets.get(name,0)+extra_height-lift)*beta*beta*(3-2*beta)
                    reach_delta=0.0
                    if advance_start is not None:
                        # Common 8 mm sagittal IK estimate, applied only after left ski clearance.
                        reach_phase=np.clip((i/rate-advance_start)/.040,0,1) if third_start is None else beta
                        reach_delta={'LSwing':-8.4,'LKnee':-1.4,'LAnkle':9.8}.get(name,0.0)*reach_phase**2*(3-2*reach_phase)
                        offset+=reach_delta
                        if third_start is None:
                            offset+=.5*reach_delta
                            offset+={"LSwing":-1.4,"LKnee":-6.6,"LAnkle":.4}.get(name,0.)*reach_phase**2*(3-2*reach_phase)
                        else:
                            fade=np.clip((i/rate-third_start)/.040,0,1) if retain_on_reload else 1.
                            offset+={"LSwing":-1.4,"LKnee":-6.6,"LAnkle":.4}.get(name,0.)*(1-fade**2*(3-2*fade))
                    stance_delta=0.0
                    # Pitch correction acts only on the load-bearing left hip during first right swing.
                    if name == 'LSwing' and brake_start is not None and catch_start is None:
                        if left_load > .25 and right_load < .025:
                            elapsed = max(0,i/rate-brake_start)
                            stance_delta=trim * np.clip(elapsed/.035,0,1)
                            offset += stance_delta
                    if third_start is not None and name.startswith("R"):
                        phase=np.clip((i/rate-third_start)/.10,0,1)
                        level=np.sin(np.pi*phase)**2
                        if return_start is not None:
                            u_return=np.clip((i/rate-return_start)/.0125,0,1)
                            return_blend=u_return*u_return*(3-2*u_return)
                            level=return_level*(1-return_blend)-.12*return_blend
                        offset+=1.3*delta*level
                    if name=='RSwing':
                        offset+=hip_feedback
                    if name=='LSwing':
                        offset+=left_feedback
                    target=n+offset+delta*(1.3 if name.startswith("R") else 1.0)*pulse
                    hip_start=rescue_start if name=='RSwing' or rescue_start is None else rescue_start+0.050
                    if hip_start is not None and name in ('RSwing','LSwing'):
                        u_rescue=np.clip((i/rate-hip_start)/.06,0,1)
                        target+=8*u_rescue*u_rescue*(3-2*u_rescue)
                        if name=='LSwing' and third_start is not None:
                            ease=np.clip((i/rate-third_start)/.035,0,1)
                            target+=4*ease**2*(3-2*ease)
                    if plant_start is not None and name.startswith('L'):
                        extension=np.clip((i/rate-plant_start)/.02,0,1)
                        target-=lift_offsets.get(name,0)*extension*extension*(3-2*extension)
                        target+={'LSwing':-1.0,'LKnee':-5.0,'LAnkle':0.0}[name]*extension*extension*(3-2*extension)
                    if cushion_start is not None and name=='RKnee' and right_load>.25:
                        bend=np.clip((i/rate-cushion_start)/.025,0,1)
                        target+=8*bend*bend*(3-2*bend)
                    if fifth_start is not None and name=='LKnee':
                        press=np.clip((i/rate-fifth_start)/.025,0,1)
                        target-=3*press**2*(3-2*press)
                    if fifth_start is not None and name.startswith('R'):
                        exchange=np.clip((i/rate-fifth_start)/.040,0,1)
                        target+=.65*delta*np.sin(np.pi*exchange)**2
                    if fifth_release is not None and name=="RKnee":
                        blend=np.clip((i/rate-fifth_release)/.0125,0,1)
                        target-=5*blend*blend*(3-2*blend)
                    if name=="RAnkle" and cushion_start is not None and fifth_start is None and right_load>.25:
                        phase=np.clip((i/rate-cushion_start)/.020,0,1)
                        target+=3*phase*phase*(3-2*phase)
                    if sixth_start is not None and name.startswith("L"):
                        phase=np.clip((i/rate-sixth_start)/.048,0,1)
                        target+={"LSwing":-3.,"LKnee":8.,"LAnkle":-5.}[name]*np.sin(np.pi*phase)**2
                    if sixth_start is not None and name=="RKnee" and right_load>.25:
                        phase=np.clip((i/rate-sixth_start)/.048,0,1)
                        target-=3*np.sin(np.pi*phase)**2
                    if name == 'RSwing' and catch_start is not None and right_load > .25:
                        stance_phase = np.clip((i/rate-catch_start)/.095, 0., 1.)
                        target += 2.0*np.sin(np.pi*stance_phase)**2
                    if second_reload is not None and name in lift_offsets:
                        phase=np.clip((i/rate-second_reload)/.13,0.,1.)
                        target+=1.5*lift_offsets[name]*np.sin(np.pi*phase)**2
                        if name == 'LKnee' and 0 < phase < 1:
                            target=max(target,n+1.5*lift_offsets[name]*np.sin(np.pi*phase)**2)
                    if name == 'LKnee' and sixth_start is not None:
                        phase = (i/rate - sixth_start)/.048
                        if 0 < phase < 1:
                            # Move from the physical lower limit toward the earlier airborne target.
                            target = max(target, lo + 5.7*np.sin(np.pi*phase)**2)
                    if name == 'LAnkle' and sixth_start is not None:
                        ankle_phase = (i/rate-sixth_start)/.048
                        if 0 < ankle_phase < 1:
                            target = min(target, hi - 5*np.sin(np.pi*ankle_phase)**2)
                    if sixth_start is not None and name == 'LSwing':
                        placement_phase = np.clip((i/rate-sixth_start)/.040, 0., 1.)
                        target -= 3 * placement_phase**2 * (3-2*placement_phase)
                    if swing_side == 'R' and name in ('RSwing','RKnee','RAnkle'):
                        exchange=np.clip((i/rate-swing_start)/.040,0,1)
                        target+=(1.15 if name == "RAnkle" else .65)*delta*np.sin(np.pi*exchange)**2
                    if swing_side == 'R' and name == 'RSwing':
                        phase = np.clip((i/rate-swing_start)/.040, 0., 1.)
                        target = min(target, hi - 3.0*np.sin(np.pi*phase)**2)
                    if swing_side == 'L' and name.startswith('L'):
                        phase = np.clip((i/rate-swing_start)/.048, 0., 1.)
                        pulse_level = np.sin(np.pi*phase)**2
                        if name == 'LSwing':
                            target -= 5*pulse_level
                        if name == 'LKnee':
                            target = max(target + 8*pulse_level, lo + 5.7*pulse_level)
                        if name == 'LAnkle':
                            target = min(target - 5*pulse_level, hi - 5*pulse_level)
                    if name == 'RAnkle' and fifth_start is not None:
                        phase=np.clip((i/rate-fifth_start)/.060,0.,1.)
                        target+=ankle_offset*np.sin(np.pi*phase)**2
                    placement_delta=0.
                    if name=='RSwing' and swing_side=='R' and frames:
                        f=frames[-1]
                        ahead_mm=f['right_marker_x_mm']-1000*f['pelvis'][0]
                        # Blend over 20 ms and hold through the detected right reload.
                        u=np.clip((i/rate-swing_start)/.020,0.,1.)
                        placement_delta=placement_gain*np.clip(.25*(ahead_mm-1.),0.,2.)*u*u*(3-2*u)
                        target+=placement_delta
                    retract_delta=0.
                    if name=='RSwing' and swing_side=='R' and right_air_since is not None:
                        blend=np.clip((i/rate-right_air_since)/.020,0.,1.)
                        retract_delta=1.5*blend**2*(3-2*blend)
                        target+=retract_delta
                    catch_delta=0.
                    if name=='LSwing' and swing_side=='L' and len(frames)>=4:
                        previous,latest=frames[-4],frames[-1]
                        vx=(latest['com'][0]-previous['com'][0])/(latest['t']-previous['t'])
                        phase=np.clip((i/rate-swing_start)/.025,0.,1.)
                        catch_delta=np.clip((-vx)*30.,0.,3.)*phase**2*(3-2*phase)
                        target+=catch_delta
                    speed_trim=0.
                    if name=='RSwing' and support_trim and swing_side=='L' and right_load>.25:
                        speed_trim=support_trim*np.sin(np.pi*np.clip((i/rate-swing_start)/.055,0.,1.))**2
                        target+=speed_trim
                    clipped=float(np.clip(target,lo,hi))
                    if name=='RSwing':
                        speed_trim_applied=clipped-float(np.clip(target-speed_trim,lo,hi))
                    if name=='LSwing':
                        left_catch_applied=clipped-float(np.clip(target-catch_delta,lo,hi))
                    if name=='RSwing':
                        right_retract_deg=clipped-float(np.clip(target-retract_delta,lo,hi))
                        measured_trim=clipped-float(np.clip(target-placement_delta,lo,hi))
                    if name.startswith('L'):
                        sagittal_targets[name]=clipped
                        applied_reach[name]=clipped-float(np.clip(target-reach_delta,lo,hi))
                    if name=='LSwing':
                        left_hip_target=clipped
                        left_hip_trim=clipped-float(np.clip(target-stance_delta,lo,hi))
                    attr.Set(clipped)
            sim.simulate(1/rate,i/rate)
            sim.fetch_results()
            headers_all,points_all=sim.get_contact_report()
            blade_loads=[0.,0.]  # L then R, vertical impulse divided by the physics timestep.
            for header in headers_all:
                pair=[str(PhysicsSchemaTools.intToSdfPath(c)) for c in (header.collider0,header.collider1)]
                if '/Ground' in pair:
                    other=next(path for path in pair if path!='/Ground')
                    if other.startswith(('/Walker/LAnkle/Proxy_BladeSegment','/Walker/RAnkle/Proxy_BladeSegment')):
                        side_index=int(other.startswith('/Walker/RAnkle/'))
                        for k in range(header.contact_data_offset,header.contact_data_offset+header.num_contact_data):
                            blade_loads[side_index]+=abs(points_all[k].impulse[2])*rate
                    else:
                        for k in range(header.contact_data_offset,header.contact_data_offset+header.num_contact_data):
                            impulse=list(points_all[k].impulse)
                            if any(impulse):
                                ground_violations.append([i,pair,impulse])
                    continue
                for k in range(header.contact_data_offset,header.contact_data_offset+header.num_contact_data):
                    point=points_all[k]
                    self_window.append([i, pair, list(point.impulse),getattr(point,'separation',None)])
            if return_start is not None and cushion_start is None and blade_loads[1]>.25:
                cushion_start=(i+1)/rate
            if plant_start is not None and fifth_start is None and blade_loads[0]>.25:
                fifth_start=(i+1)/rate
                x,y,_,_=phys.get_rigidbody_transformation('/Walker/Pelvis')['rotation']
                onset_tilt=math.degrees(math.acos(float(np.clip(1-2*(x*x+y*y),-1,1))))
            if fifth_release is not None and sixth_start is None and blade_loads[1]>.25:
                sixth_start=(i+1)/rate
            blade_load_samples.append(blade_loads)
            if .32<i/rate:
                def low(path,verts):
                    p=phys.get_rigidbody_transformation(path)
                    x,y,z,w=p['rotation'];v=np.array([x,y,z])
                    return 1000*((verts+2*np.cross(v,np.cross(v,verts)+w*verts))[:,2].min()+p['position'][2])
                x,y,z,w=phys.get_rigidbody_transformation('/Walker/Pelvis')['rotation']
                fine.append([(i+1)/rate,low('/Walker/LAnkle',left_sole),low('/Walker/RAnkle',sole),*blade_loads,math.degrees(math.acos(float(np.clip(1-2*(x*x+y*y),-1,1))))])

                if sixth_start is not None and fine[-1][1]>.1 and blade_loads[0]<.025 and blade_loads[1]>.25:
                    sixth_air=True
                if sixth_air and seventh_start is None and blade_loads[0]>.25:
                    seventh_start=(i+1)/rate
                    swing_start=seventh_start
                    swing_side="R"
                fine[-1].extend([low('/Walker/LAnkle',cooked['L']), low('/Walker/RAnkle',cooked['R'])])
                if swing_side is not None:
                    side_index=int(swing_side == 'R')
                    if fine[-1][6+side_index]>.1 and blade_loads[side_index]<.025 and blade_loads[1-side_index]>.25:
                        if not cleared and swing_side=="R":
                            right_air_since=(i+1)/rate
                        cleared=True
                    if cleared and blade_loads[side_index]>.25:
                        swing_start=(i+1)/rate
                        exchanges.append([swing_side,swing_start])
                        support_trim=0.
                        if swing_side=="R" and len(frames)>=3:
                            a,b=frames[-3],frames[-1]
                            vx=(b['com'][0]-a['com'][0])/(b['t']-a['t'])
                            if previous_right_vx is not None and vx<previous_right_vx and vx<.015:
                                support_trim=float(np.clip((.015-vx)*60.,0.,1.))
                            previous_right_vx=vx
                        swing_side='L' if side_index else 'R'
                        cleared=False
                        right_air_since=None
                        if eighth_start is None:
                            eighth_start=swing_start
                if fifth_start is not None and fifth_release is None and fine[-1][2]>.1 and blade_loads[1]<.025 and blade_loads[0]>.25:
                    fifth_release=(i+1)/rate

            if i % (rate//120)==0:
                state = phys.get_rigidbody_transformation('/Walker/Pelvis')
                if not state['ret_val']: raise RuntimeError('No native pelvis transform')
                headers,points=headers_all,points_all
                contacts=[]
                self_pairs=[]
                for h in headers:
                    paths=[str(PhysicsSchemaTools.intToSdfPath(c)) for c in (h.collider0,h.collider1)]
                    if '/Ground' not in paths:
                        if h.num_contact_data: self_pairs.append(paths)
                        continue
                    other=next(p for p in paths if p!='/Ground')
                    for k in range(h.contact_data_offset,h.contact_data_offset+h.num_contact_data):
                        point=points[k]
                        if abs(point.impulse[2])>0:
                            contacts.append([other,list(point.position),abs(point.impulse[2])*rate])
                poses={}
                weighted=np.zeros(3)
                for path,(mass,local) in bodies.items():
                    body=phys.get_rigidbody_transformation(path)
                    poses[path]=list(body['position'])+list(body['rotation'])
                    x,y,z,w=body['rotation']
                    v=np.array([x,y,z])
                    rotated=local+2*np.cross(v,np.cross(v,local)+w*local)
                    weighted+=mass*(np.array(body['position'])+rotated)
                com=weighted/sum(m for m,c in bodies.values())
                ankle=phys.get_rigidbody_transformation('/Walker/RAnkle')
                x,y,z,w=ankle['rotation']; v=np.array([x,y,z])
                xyz=sole+2*np.cross(v,np.cross(v,sole)+w*sole)+ankle['position']
                right_load=sum(c[2] for c in contacts if '/RAnkle/Proxy_BladeSegment' in c[0])
                left_load=sum(c[2] for c in contacts if '/LAnkle/Proxy_BladeSegment' in c[0])
                if i/rate>.15 and right_load<.025 and left_load>.025 and xyz[:,2].min()>.0001 and not swing_air:
                    swing_air=True
                    brake_start=i/rate
                    brake_level=release
                lp=poses['/Walker/LAnkle']
                lv=np.array(lp[3:6])
                left_world=left_sole+2*np.cross(lv,np.cross(lv,left_sole)+lp[6]*left_sole)+lp[:3]
                left_height=left_world[:,2].min()
                qx,qy,qz,qw=state['rotation']
                sample_pitch=math.degrees(math.asin(np.clip(2*(qw*qy-qz*qx),-1,1)))
                if prep_pitch is None and i/rate>=.10 and left_load>.25 and right_load>.25:
                    prep_pitch=sample_pitch
                if swing_air and catch_start is None and right_load>.25:
                    catch_start=(i+1)/rate
                    reference_pitch=sample_pitch
                if catch_start is not None and advance_start is None and left_load<.025 and right_load>.25 and left_height>.0001:
                    advance_start=(i+1)/rate
                if advance_start is not None and third_start is None and left_load>1 and left_load>right_load:
                    third_start=(i+1)/rate
                    retain_on_reload=sample_pitch>13.
                if third_start is not None and return_start is None and right_load<.025 and left_load>.25 and xyz[:,2].min()>.0001:
                    return_start=(i+1)/rate
                    return_level=np.sin(np.pi*np.clip((i/rate-third_start)/.10,0,1))**2
                if rescue_start is None and advance_start is not None:
                    rescue_start=(i+1)/rate
                if return_start is not None and second_reload is None and right_load>.25:
                    second_reload=(i+1)/rate
                if return_start is not None and plant_start is None and right_load>.25 and left_load<.025 and fine and fine[-1][6]>.1:
                    plant_start=(i+1)/rate
                frames.append(dict(speed_trim_deg=speed_trim_applied,ankle_stiffness_fraction_LR=ankle_factors.copy(),right_retract_deg=right_retract_deg,left_catch_deg=left_catch_applied,right_placement_trim_deg=measured_trim,exchanges=list(exchanges),eighth_start=eighth_start,seventh_start=seventh_start,cushion_start=cushion_start,fifth_start=fifth_start,onset_tilt=onset_tilt,plant_start=plant_start,rescue_start=rescue_start,prep_pitch=prep_pitch,return_start=return_start,left_feedback_deg=left_feedback,right_hip_feedback_deg=hip_feedback,substep_start=i+1-len(blade_load_samples),blade_loads_LR_N=blade_load_samples,ground_violations=ground_violations,left_targets_deg=sagittal_targets.copy(),applied_reach_deg=applied_reach.copy(),left_hip_target_deg=left_hip_target,left_hip_applied_target_offset_deg=left_hip_trim,third_start=third_start,advance_start=advance_start,catch_start=catch_start,left_low_mm=left_height*1000,left_marker_x_mm=float(left_world[0,0]*1000),brake_start=brake_start,self_impulses=self_window,self_pairs=self_pairs,poses=poses,right_low_mm=float(xyz[:,2].min()*1000),right_marker_x_mm=float(xyz[0,0]*1000),t=(i+1)/rate,com=com.tolist(),contacts=contacts,pelvis=list(state['position']),quaternion=list(state['rotation'])))
                self_window=[]
                ground_violations=[]
                blade_load_samples=[]
        timeline.stop()
        app.update()
        (root/f'ski-speed-support-{start_case}-{rate}-frames.json').write_text(json.dumps(frames))
        (root/f'ski-speed-support-{start_case}-{rate}.json').write_text(json.dumps(fine))
finally:
    app.close()

"""Reproducible 3D design examples, explicitly synthetic (not a PDE solution)."""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, Normalize
from palette_contract import build_palette
from matplotlib.cm import ScalarMappable
from matplotlib.ticker import MaxNLocator
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    palette_file = ROOT / "templates/figures/palettes.json"
    palette = json.loads(palette_file.read_text(encoding="utf-8"))
    colors = palette["categorical"]["user_ember_v1"]
    cmap = ListedColormap(build_palette(palette["sequential"]["user_ember_v1"]), name="user_ember_v1").with_extremes(bad="#999999")
    norm = Normalize(0, 1)
    plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":10,
                         "text.color":palette["text"], "axes.labelcolor":palette["text"],
                         "xtick.color":palette["text"], "ytick.color":palette["text"],
                         "axes.edgecolor":"#9DAAAA", "savefig.facecolor":palette["background"],
                         "figure.facecolor":palette["background"]})
    records = []

    def base(title, subtitle):
        fig = plt.figure(figsize=(8,6), dpi=180)
        ax = fig.add_subplot(111, projection="3d", computed_zorder=False)
        ax.set_facecolor(palette["background"])
        ax.set_proj_type("ortho")
        ax.view_init(elev=25, azim=-57)
        for axis in (ax.xaxis,ax.yaxis,ax.zaxis):
            axis.pane.fill=False
            axis._axinfo["grid"]["color"]=(.73,.79,.78,.33)
        ax.tick_params(labelsize=9,pad=1)
        ax.xaxis.set_major_locator(MaxNLocator(3))
        ax.yaxis.set_major_locator(MaxNLocator(3))
        ax.zaxis.set_major_locator(MaxNLocator(4))
        fig.text(.075,.94,title,fontsize=17,fontweight="normal")
        fig.text(.075,.90,subtitle,fontsize=11,color="#53636D")
        fig.text(.075,.035,"SYNTHETIC DESIGN EXAMPLE  /  not a computed drying result",fontsize=9,color="#53636D")
        fig.subplots_adjust(left=.04,right=.84,bottom=.09,top=.86)
        return fig,ax

    def bar(fig,ax,label):
        cax=fig.add_axes([.865,.29,.018,.39])
        cb=fig.colorbar(ScalarMappable(norm=norm,cmap=cmap),cax=cax)
        cb.set_label(label,fontsize=9,labelpad=8)
        cb.outline.set_visible(False)
        cb.ax.tick_params(labelsize=8,length=2)

    def save(fig,name,story,formula,scalar=False):
        path=out/(name+".png")
        fig.savefig(path,dpi=300)
        plt.close(fig)
        with Image.open(path) as im:
            dimensions=list(im.size)
        records.append({"id":name,"path":path.name,"research_purpose":story,
                        "data_origin":"synthetic_design_example","formula_or_geometry":formula,
                        "quantitative_color_lighting":"unlit colormap, shade=False" if scalar else "categorical geometry, no quantitative color claim",
                        "camera":"orthographic; fixed per scene","units":"dimensionless normalized coordinates",
                        "dimensions_px":dimensions,"dpi":300,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
        records[-1]["recommended_min_width_mm"] = 170

    # 01: geometry plus an analytic interior scalar. Do not label as measured temperature.
    fig,ax=base("01  Cutaway field", "An exposed interior, an explicit boundary, a controlled scalar map")
    theta=np.linspace(.65,2*np.pi-.65,90)
    z=np.linspace(-1.25,1.25,45)
    A,Z=np.meshgrid(theta,z)
    scalar=lambda r,z: .15+.85*(1-r*r)*np.exp(-.24*z*z)
    ax.plot_surface(np.cos(A),np.sin(A),Z,facecolors=cmap(scalar(np.ones_like(Z),Z)),linewidth=0,shade=False)
    rr,zz=np.meshgrid(np.linspace(0,1,45),z)
    for angle in (.65,2*np.pi-.65):
        ax.plot_surface(rr*np.cos(angle),rr*np.sin(angle),zz,facecolors=cmap(scalar(rr,zz)),shade=False,linewidth=0,antialiased=True)
    R,A=np.meshgrid(np.linspace(0,1,40),theta)
    for height in (-1.25,1.25):
        ax.plot_surface(R*np.cos(A),R*np.sin(A),R*0+height,facecolors=cmap(scalar(R,height)),shade=False,linewidth=0)
    ax.set(xlabel="x / R",ylabel="y / R",zlabel="z / R",xlim=(-1.1,1.1),ylim=(-1.1,1.1),zlim=(-1.35,1.35))
    ax.set_box_aspect((1,1,1.25));ax.view_init(elev=24,azim=34)
    bar(fig,ax,"Illustrative scalar u")
    save(fig,"01-cutaway","Reveal geometry and interior variation without hiding the boundary","u=.15+.85*(1-r^2)*exp(-.24*z^2), r<=1",True)

    # 02: a true three-variable response and its plane projection.
    fig,ax=base("02  Response surface", "A surface and projected contours share the same normalization")
    x,y=np.meshgrid(np.linspace(0,1,65),np.linspace(0,1,65))
    u=.15+.75*(1-np.exp(-3*x))*(.65+.35*y*y)
    ax.plot_surface(x,y,u,cmap=cmap,norm=norm,shade=False,linewidth=0,antialiased=True)
    ax.contour(x,y,u,zdir="z",offset=0,levels=np.linspace(.2,.8,6),cmap=cmap,norm=norm,linewidths=1.1)
    ax.set(xlabel="Normalized input a",ylabel="Normalized input b",zlabel="Response u",zlim=(0,1))
    ax.set_box_aspect((1.15,1,.8));bar(fig,ax,"Illustrative response u")
    save(fig,"02-response-surface","Show a nonlinear joint response with a readable projected view","u=.15+.75*(1-exp(-3*a))*(.65+.35*b^2)",True)

    # 03: categorical spatial slices; the same numeric color limits are kept.
    fig,ax=base("03  Parallel field slices", "Several planes, one scalar range, no hidden interpolation")
    x,y=np.meshgrid(np.linspace(-1,1,50),np.linspace(-1,1,50))
    for level in (0,.65,1.3,1.95):
        u=np.exp(-1.8*(x*x+y*y))*(1-.25*level)
        ax.plot_surface(x,y,x*0+level,facecolors=cmap(norm(u)),shade=False,linewidth=0,antialiased=True)
    ax.set(xlabel="Normalized x",ylabel="Normalized y",zlabel="Slice position z",zlim=(-.05,2.1))
    ax.set_box_aspect((1,1,1.1));bar(fig,ax,"Illustrative scalar u")
    save(fig,"03-field-slices","Compare a scalar on several spatial planes with shared limits","u=exp(-1.8*(x^2+y^2))*(1-.25*z)",True)
    records[-1]["paired_view"] = "07-slice-companion.png"

    # 04: analytic paths, not a claimed solution of a flow equation.
    fig,ax=base("04  Spatial trajectories", "Category colors; direction and depth remain visible")
    t=np.linspace(0,2.6*np.pi,220)
    for index,radius in enumerate((.4,.65,.9)):
        z=np.linspace(0,2,len(t))
        ax.plot(radius*np.cos(t),radius*np.sin(t),z,lw=2.2,color=colors[index],ls=("-","--","-.")[index],label=f"r = {radius:g}",zorder=8)
        for k in (55,150):
            dx=-radius*np.sin(t[k]);dy=radius*np.cos(t[k]);dz=2/(2.6*np.pi)
            ax.quiver(radius*np.cos(t[k]),radius*np.sin(t[k]),z[k],dx,dy,dz,length=.18,normalize=True,color=colors[index],linewidth=1.2)
    ax.set(xlabel="Normalized x",ylabel="Normalized y",zlabel="Path parameter z",zlim=(0,2.1))
    ax.set_box_aspect((1,1,1.05))
    fig.legend(*ax.get_legend_handles_labels(),loc="upper left",bbox_to_anchor=(.07,.86),ncol=3,frameon=False,fontsize=10)
    save(fig,"04-spatial-trajectories","Explain three spatial paths and their directions","x=r*cos(t), y=r*sin(t), z=2*t/(2.6*pi); r=.4,.65,.9")

    # 05: a real geometric feasible set; transparency is geometry, not a value scale.
    fig,ax=base("05  Feasible geometry", "A simplex, its boundary and a visible interior point")
    points=np.array([[0,0,0],[1,0,0],[0,1,0],[0,0,1]])
    faces=[[points[i] for i in ids] for ids in ((0,1,2),(0,1,3),(0,2,3),(1,2,3))]
    ax.add_collection3d(Poly3DCollection(faces,facecolors=[colors[0],colors[1],colors[2],colors[1]],edgecolors="#6A8385",linewidths=1,alpha=.2))
    for i in range(4):
        for j in range(i+1,4):
            ax.plot(*points[[i,j]].T,color="#526F78",lw=1.4,zorder=12)
    ax.scatter([.2],[.25],[.3],s=55,color=colors[3],edgecolor="white",linewidth=1,zorder=30)
    fig.text(.075,.825,"Interior point: (0.20, 0.25, 0.30)",fontsize=10,color=palette["text"])
    ax.set(xlabel="x",ylabel="y",zlabel="z",xlim=(0,1.05),ylim=(0,1.05),zlim=(0,1.05));ax.set_box_aspect((1,1,1))
    save(fig,"05-feasible-region","Make the spatial constraint and a feasible point explicit","x,y,z>=0, x+y+z<=1; illustrative point (.2,.25,.3)")

    # 06: spatially embedded graph, no arbitrary force layout pretending to be a map.
    fig,ax=base("06  Spatial network", "Known coordinates, restrained edges and identifiable nodes")
    pts=np.array([[x,y,z] for z in (0,1) for y in (0,1) for x in (0,1)],dtype=float)
    for i in range(8):
        for j in range(i+1,8):
            if np.sum(np.abs(pts[i]-pts[j]))==1:
                ax.plot(*pts[[i,j]].T,color="#A2B3B4",lw=1.7,zorder=3)
    for i,p in enumerate(pts):
        ax.scatter(*p,s=85,color=colors[(i//2)%4],edgecolor="#F7F8F5",linewidth=1.8,zorder=20)
        ax.text(*(p+np.array([.025,.025,.06])),str(i+1),fontsize=10,zorder=30)
    ax.set(xlabel="Normalized x",ylabel="Normalized y",zlabel="Normalized z",xlim=(-.15,1.2),ylim=(-.15,1.2),zlim=(-.15,1.2));ax.set_box_aspect((1,1,1))
    save(fig,"06-spatial-network","Show a network whose three-dimensional positions carry actual geometric meaning","unit cube vertices; edges connect points at Manhattan distance one")

    # Companion planes remove the occlusion inherent in a 3D stack.
    fig,axes=plt.subplots(2,2,figsize=(8,6))
    axes=axes.ravel()
    x,y=np.meshgrid(np.linspace(-1,1,50),np.linspace(-1,1,50))
    for ax,level in zip(axes,(0,.65,1.3,1.95)):
        u=np.exp(-1.8*(x*x+y*y))*(1-.25*level)
        ax.imshow(u,origin="lower",extent=(-1,1,-1,1),cmap=cmap,norm=norm,interpolation="nearest")
        ax.set(title=f"z = {level:g}",xlabel="Normalized x",xticks=(-1,0,1),yticks=(-1,0,1))
        ax.tick_params(labelsize=10)
    axes[0].set_ylabel("Normalized y")
    axes[2].set_ylabel("Normalized y")
    fig.subplots_adjust(left=.10,right=.86,bottom=.14,top=.82,wspace=.25,hspace=.5)
    cax=fig.add_axes([.91,.25,.018,.47]);fig.colorbar(ScalarMappable(norm=norm,cmap=cmap),cax=cax).set_label("Illustrative scalar u")
    fig.text(.06,.93,"07  Unoccluded slice comparison",fontsize=16)
    fig.text(.06,.045,"SYNTHETIC DESIGN EXAMPLE  /  same fields and limits as the 3D stack",fontsize=9,color="#53636D")
    save(fig,"07-slice-companion","Provide complete unoccluded views of the same four fields in figure03","u=exp(-1.8*(x^2+y^2))*(1-.25*z)",True)
    records[-1]["dimension"]="2D companion to figure03"

    # A compact real-image atlas for review, not a substitute for individual figure QA.
    sheet=Image.new("RGB",(1800,980),palette["background"])
    draw=ImageDraw.Draw(sheet)
    font_path=Path("C:/Windows/Fonts/segoeui.ttf")
    font=ImageFont.truetype(str(font_path),28) if font_path.is_file() else ImageFont.load_default()
    small=ImageFont.truetype(str(font_path),17) if font_path.is_file() else ImageFont.load_default()
    draw.text((40,20),"USER EMBER SCIENTIFIC 3D  /  SIX REPRODUCIBLE STUDIES",font=font,fill=palette["text"])
    draw.text((40,61),"All geometry and fields below are explicitly synthetic design examples.",font=small,fill="#53636D")
    for index,record in enumerate(records[:6]):
        with Image.open(out/record["path"]) as im:
            im.thumbnail((570,410),Image.Resampling.LANCZOS)
            x=30+(index%3)*590;y=100+(index//3)*425
            sheet.paste(im,(x,y))
    for i,color in enumerate(colors):
        x=700+i*75
        draw.rounded_rectangle((x,940,x+58,954),radius=6,fill=color)
    draw.text((40,931),"Palette: user_ember_v1; line styles distinguish categories",font=small,fill=palette["text"])
    sheet.save(out/"gallery.png")
    manifest={"data_origin":"synthetic_design_example","not_a_solution_to_reference_paper":True,
              "backend":"Matplotlib mplot3d Agg","versions":{"matplotlib":matplotlib.__version__,"numpy":np.__version__},
              "palette_path":str(palette_file.relative_to(ROOT)),"palette_sha256":hashlib.sha256(palette_file.read_bytes()).hexdigest(),
              "code_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),"figures":records,
              "actual_visual_review":"pending; open gallery and individual figures before passing"}
    (out/"figure-manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"three_dimensional_studies":6,"figures_including_companion":len(records),"gallery":str(out/"gallery.png"),"backend":"Matplotlib Agg","synthetic":True},ensure_ascii=True))


if __name__ == "__main__":
    main()
